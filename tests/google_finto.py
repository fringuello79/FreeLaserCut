# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Google finto per le prove di Google Drive (0.23.8): pagina del consenso, indirizzo delle chiavi, Drive.

Gira su 127.0.0.1 in un filo a parte e tiene tutto in memoria. Segue le stesse regole essenziali di quello vero:
- il codice del consenso si scambia una volta sola, con la prova di chi l'ha chiesto (PKCE S256) e lo stesso indirizzo
  di ritorno;
- con il permesso «drive.file» il programma vede solo i file `visibile` (creati da lui o scelti nel selettore);
- un file si manda in due passi (apertura della sessione, poi i byte).
Registra ogni richiesta (`richieste`), così le prove guardano che cosa è partito davvero. `consenso` dice che cosa
fa «la persona» nella pagina di Google; `guasto` fa rispondere male apposta.
"""
import base64
import hashlib
import json
import re
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SCOPE = "https://www.googleapis.com/auth/drive.file"
CARTELLA = "application/vnd.google-apps.folder"


class Finto:
    def __init__(self):
        self.client_id = "prova-1234.apps.googleusercontent.com"
        self.segreto = ""         # se non è vuoto, l'indirizzo delle chiavi lo pretende
        self.account = {"displayName": "Mario Prova", "emailAddress": "mario@example.com", "permissionId": "1111111111"}
        self.file = {}            # id -> {"name", "mimeType", "data", "modifiedTime", "parents", "trashed", "visibile"}
        self.richieste = []       # [(metodo, percorso, intestazioni, corpo)]
        self.auth = []            # parametri di ogni pagina del consenso aperta
        self.codici = {}
        self.rinnovi = {}         # chiave lunga -> True se vale
        self.brevi = {}           # chiave breve -> scadenza
        self.sessioni = {}
        self.consenso = "ok"      # ok | nega | stato | senza_permesso | muto | senza_rinnovo
        self.scelti = []          # i file che «la persona» sceglie nel selettore
        self.guasto = None
        self.durata = 3600
        self.pagina = 100         # file per pagina dell'elenco
        self.altrove = []         # richieste arrivate al secondo servizio (rinvii)
        self._n = 0
        self._tempo = 0
        finto = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_a):
                pass

            def _manda(self, stato, corpo=b"", tipo="application/json", extra=None):
                if isinstance(corpo, (dict, list)):
                    corpo = json.dumps(corpo).encode("utf-8")
                self.send_response(stato)
                self.send_header("Content-Type", tipo)
                self.send_header("Content-Length", str(len(corpo)))
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                try:
                    self.wfile.write(corpo)
                except ConnectionError:  # su Windows è ConnectionAbortedError
                    pass

            def _tutto(self, metodo):
                n = int(self.headers.get("Content-Length") or 0)
                corpo = self.rfile.read(n) if n else b""
                finto.richieste.append((metodo, self.path, {k.lower(): v for k, v in self.headers.items()}, corpo))
                if finto.guasto == "rete":
                    self.close_connection = True
                    return self.connection.close()
                try:
                    r = finto.rispondi(metodo, self.path, self.headers, corpo)
                except Exception as exc:  # noqa: BLE001
                    r = (500, {"error": {"code": 500, "message": str(exc), "status": "INTERNAL"}})
                self._manda(*r)

            do_GET = lambda self: self._tutto("GET")  # noqa: E731
            do_POST = lambda self: self._tutto("POST")  # noqa: E731
            do_PUT = lambda self: self._tutto("PUT")  # noqa: E731
            do_PATCH = lambda self: self._tutto("PATCH")  # noqa: E731

        class Altro(BaseHTTPRequestHandler):  # un secondo indirizzo locale: dove portano i rinvii
            def log_message(self, *_a):
                pass

            def do_GET(self):
                finto.altrove.append((self.path, {k.lower(): v for k, v in self.headers.items()}))
                corpo = b"contenuto dal secondo indirizzo"
                self.send_response(200)
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

        self._srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self._srv.daemon_threads = True
        self._altro = ThreadingHTTPServer(("127.0.0.1", 0), Altro)
        self._altro.daemon_threads = True
        self.url = f"http://127.0.0.1:{self._srv.server_address[1]}"
        self.url_altro = f"http://127.0.0.1:{self._altro.server_address[1]}"
        for s in (self._srv, self._altro):
            threading.Thread(target=s.serve_forever, daemon=True).start()

    def chiudi(self):
        for s in (self._srv, self._altro):
            s.shutdown()
            s.server_close()

    # ---- attrezzi per le prove
    def nuovo_id(self, prefisso="file"):
        self._n += 1
        return f"{prefisso}_{self._n:04d}_AbCdEfGh"

    def adesso(self):
        self._tempo += 1  # ogni modifica ha un'ora diversa e crescente
        return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(1_795_000_000 + self._tempo))

    def metti(self, nome, dati=b"x", visibile=False, tipo="application/octet-stream", cartella=None, cestino=False,
              scrivibile=True):
        """Un file (o una cartella, con tipo=CARTELLA) già nel Drive della persona. visibile=False: il programma non
        lo vede finché non viene scelto nel selettore."""
        fid = self.nuovo_id()
        self.file[fid] = {"name": nome, "mimeType": tipo, "data": bytes(dati), "modifiedTime": self.adesso(),
                          "parents": [cartella] if cartella else [], "trashed": cestino, "visibile": visibile,
                          "scrivibile": scrivibile}
        return fid

    def browser(self, url):
        """Fa quello che farebbe il browser della persona: apre la pagina e segue il ritorno verso il programma."""
        def vai():
            try:
                apri = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with apri.open(url, timeout=10) as r:
                    r.read()
            except Exception:  # noqa: BLE001  (pagina muta, errore 400 del programma…)
                pass

        threading.Thread(target=vai, daemon=True).start()
        return True

    def cartelle(self):
        return [i for i, f in self.file.items() if f["mimeType"] == CARTELLA and not f["trashed"]]

    # ---- risposte
    def _scheda(self, fid, campi=None):
        f = self.file[fid]
        d = {"kind": "drive#file", "id": fid, "name": f["name"], "mimeType": f["mimeType"],
             "modifiedTime": f["modifiedTime"], "trashed": f["trashed"], "parents": list(f["parents"])}
        if f["mimeType"] != CARTELLA and not f["mimeType"].startswith("application/vnd.google-apps."):
            d["size"] = str(len(f["data"]))
        if f["mimeType"] == CARTELLA:
            d["capabilities"] = {"canAddChildren": f.get("scrivibile", True)}
        return d

    @staticmethod
    def _errore(stato, motivo, status):
        return stato, {"error": {"code": stato, "message": motivo, "status": status,
                                 "errors": [{"domain": "global", "reason": motivo, "message": motivo}]}}

    def rispondi(self, metodo, percorso, h, corpo):
        u = urllib.parse.urlsplit(percorso)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        p = u.path
        if p == "/o/oauth2/v2/auth":
            return self._consenso(q)
        if p == "/token":
            return self._chiavi(dict(urllib.parse.parse_qsl(corpo.decode("ascii"))))
        if p == "/revoke":
            t = dict(urllib.parse.parse_qsl(corpo.decode("ascii"))).get("token")
            if t not in self.rinnovi:
                return 400, {"error": "invalid_token"}
            self.rinnovi[t] = False
            self.brevi.clear()
            return 200, {}
        if p.startswith("/sessione/"):  # i byte di un file: l'indirizzo della sessione vale da solo
            return self._byte(p.rsplit("/", 1)[1], corpo, h)
        # ---- Drive: serve la chiave breve
        g = self.guasto
        if g == "500":
            return self._errore(500, "backendError", "INTERNAL")
        if g == "limite":
            return self._errore(429, "rateLimitExceeded", "RESOURCE_EXHAUSTED")
        if g == "non_json":
            return 200, b"<html>pagina di un proxy</html>", "text/html"
        if g == "grande":
            return 200, b"{\"files\": [" + b" " * (3 * 1024 * 1024) + b"]}"
        if g == "elenco_strano":
            return 200, {"files": [{"id": "../../etc", "name": "x.svg"}, {"id": 7}, "testo", None,
                                   {"id": "buono_0001_AbCdEfGh", "name": "‮gvs.buono\x00.svg", "size": "abc"}]}
        if g == "401_una":
            self.guasto = None
            return self._errore(401, "authError", "UNAUTHENTICATED")
        chiave = (h.get("Authorization") or "")[7:]
        if g == "401_sempre" or self.brevi.get(chiave, 0) < time.time():
            return self._errore(401, "authError", "UNAUTHENTICATED")
        if p == "/drive/v3/about":
            return 200, {"user": dict(self.account)}
        if p == "/drive/v3/files" and metodo == "GET":
            return self._elenco(q)
        if p == "/drive/v3/files" and metodo == "POST":
            d = json.loads(corpo.decode("utf-8"))
            for g_id in d.get("parents", []):  # una cartella dentro un'altra: quella sopra deve essere visibile
                c = self.file.get(g_id)
                if c is None or c["mimeType"] != CARTELLA or c["trashed"] or not c["visibile"]:
                    return self._errore(404, "notFound", "NOT_FOUND")
                if not c.get("scrivibile", True):
                    return self._errore(403, "insufficientFilePermissions", "PERMISSION_DENIED")
            fid = self.nuovo_id("cart")
            self.file[fid] = {"name": d["name"], "mimeType": d.get("mimeType", "application/octet-stream"), "data": b"",
                              "modifiedTime": self.adesso(), "parents": d.get("parents", []), "trashed": False,
                              "visibile": True}
            return 200, self._scheda(fid)
        m = re.fullmatch(r"/drive/v3/files/([^/]+)", p)
        if m and metodo == "GET":
            fid = m.group(1)
            f = self.file.get(fid)
            if f is None or not f["visibile"]:
                return self._errore(404, "notFound", "NOT_FOUND")
            if q.get("alt") == "media":
                if g == "rinvio_fuori":
                    return 302, b"", "text/plain", {"Location": "http://example.invalid/rubato"}
                if g == "rinvio_locale":
                    return 302, b"", "text/plain", {"Location": self.url_altro + "/file"}
                if f["mimeType"].startswith("application/vnd.google-apps."):
                    return self._errore(403, "fileNotDownloadable", "PERMISSION_DENIED")
                return 200, f["data"], f["mimeType"]
            return 200, self._scheda(fid)
        m = re.fullmatch(r"/upload/drive/v3/files(?:/([^/]+))?", p)
        if m and q.get("uploadType") == "resumable":
            fid = m.group(1)
            d = json.loads(corpo.decode("utf-8")) if corpo else {}
            if (metodo == "PATCH") != bool(fid):
                return self._errore(400, "badRequest", "INVALID_ARGUMENT")
            if fid and (fid not in self.file or not self.file[fid]["visibile"]):
                return self._errore(404, "notFound", "NOT_FOUND")
            for g_id in d.get("parents", []):
                c = self.file.get(g_id)
                if c is None or c["mimeType"] != CARTELLA or c["trashed"] or not c["visibile"]:
                    return self._errore(404, "notFound", "NOT_FOUND")
                if not c.get("scrivibile", True):
                    return self._errore(403, "insufficientFilePermissions", "PERMISSION_DENIED")
            sid = self.nuovo_id("sess")
            self.sessioni[sid] = {"id": fid, "meta": d, "lunghezza": int(h.get("X-Upload-Content-Length") or -1),
                                  "tipo": h.get("X-Upload-Content-Type")}
            return 200, b"", "application/json", {"Location": f"{self.url}/sessione/{sid}"}
        return self._errore(404, "notFound", "NOT_FOUND")

    def _consenso(self, q):
        self.auth.append(dict(q))
        ritorno = q.get("redirect_uri", "")
        if (q.get("client_id") != self.client_id or q.get("response_type") != "code" or q.get("scope") != SCOPE
                or not re.fullmatch(r"http://127\.0\.0\.1:\d+", ritorno) or q.get("code_challenge_method") != "S256"
                or not q.get("code_challenge") or not q.get("state")):
            return 400, b"richiesta sbagliata", "text/plain"
        if self.consenso == "muto":
            return 200, b"<html>la persona non fa niente</html>", "text/html"
        if self.consenso == "nega":
            return 302, b"", "text/plain", {"Location": ritorno + "?" + urllib.parse.urlencode(
                {"error": "access_denied", "state": q["state"]})}
        self._n += 1
        codice = f"codice-{self._n}"
        self.codici[codice] = {"sfida": q["code_challenge"], "ritorno": ritorno, "usato": False,
                               "permesso": self.consenso != "senza_permesso"}
        out = {"state": "sbagliato" if self.consenso == "stato" else q["state"], "code": codice, "scope": SCOPE}
        if q.get("trigger_onepick") == "true":
            if q.get("prompt") != "consent":
                return 400, b"il selettore vuole prompt=consent", "text/plain"
            for fid in self.scelti:
                self.file[fid]["visibile"] = True
            if self.scelti:
                out["picked_file_ids"] = ",".join(self.scelti)
        return 302, b"", "text/plain", {"Location": ritorno + "?" + urllib.parse.urlencode(out)}

    def _chiavi(self, d):
        if d.get("client_id") != self.client_id:
            return 401, {"error": "invalid_client", "error_description": "The OAuth client was not found."}
        if self.segreto and "client_secret" not in d:  # come Google vero con un client «App desktop» (29/11/2026)
            return 400, {"error": "invalid_request", "error_description": "client_secret is missing."}
        if self.segreto and d.get("client_secret") != self.segreto:
            return 401, {"error": "invalid_client", "error_description": "Unauthorized"}
        if self.guasto == "chiavi_500":
            return 503, b"servizio non disponibile", "text/plain"
        self._n += 1
        if d.get("grant_type") == "authorization_code":
            c = self.codici.get(d.get("code"))
            prova = base64.urlsafe_b64encode(hashlib.sha256((d.get("code_verifier") or "").encode()).digest()
                                             ).rstrip(b"=").decode()
            if c is None or c["usato"] or c["ritorno"] != d.get("redirect_uri") or c["sfida"] != prova:
                return 400, {"error": "invalid_grant", "error_description": "Bad Request"}
            c["usato"] = True
            breve, lunga = f"breve-{self._n}", f"lunga-{self._n}"
            self.brevi[breve] = time.time() + self.durata
            self.rinnovi[lunga] = True
            out = {"access_token": breve, "expires_in": self.durata, "token_type": "Bearer",
                   "scope": SCOPE if c["permesso"] else "openid"}
            if self.consenso != "senza_rinnovo":
                out["refresh_token"] = lunga
            return 200, out
        if d.get("grant_type") == "refresh_token":
            if not self.rinnovi.get(d.get("refresh_token")):
                return 400, {"error": "invalid_grant", "error_description": "Token has been expired or revoked."}
            breve = f"breve-{self._n}"
            self.brevi[breve] = time.time() + self.durata
            return 200, {"access_token": breve, "expires_in": self.durata, "token_type": "Bearer", "scope": SCOPE}
        return 400, {"error": "unsupported_grant_type"}

    def _elenco(self, q):
        cerca = q.get("q", "")
        ids = [i for i, f in self.file.items() if f["visibile"]]
        if "trashed = false" in cerca:
            ids = [i for i in ids if not self.file[i]["trashed"]]
        if f"mimeType != '{CARTELLA}'" in cerca:
            ids = [i for i in ids if self.file[i]["mimeType"] != CARTELLA]
        if f"mimeType = '{CARTELLA}'" in cerca:
            ids = [i for i in ids if self.file[i]["mimeType"] == CARTELLA]
        m = re.search(r"name = '((?:[^'\\]|\\.)*)'", cerca)
        if m:
            nome = re.sub(r"\\(.)", r"\1", m.group(1))
            ids = [i for i in ids if self.file[i]["name"] == nome]
        m = re.search(r"'([^']+)' in parents", cerca)
        if m:
            ids = [i for i in ids if m.group(1) in self.file[i]["parents"]]
        ids.sort(key=lambda i: self.file[i]["modifiedTime"], reverse="desc" in q.get("orderBy", ""))
        da = int(q.get("pageToken") or 0)
        out = {"files": [self._scheda(i) for i in ids[da:da + self.pagina]]}
        if da + self.pagina < len(ids):
            out["nextPageToken"] = str(da + self.pagina)
        return 200, out

    def _byte(self, sid, corpo, h):
        s = self.sessioni.pop(sid, None)
        if s is None:
            return self._errore(404, "notFound", "NOT_FOUND")
        if self.guasto == "spazio":
            return self._errore(403, "storageQuotaExceeded", "PERMISSION_DENIED")
        if s["lunghezza"] != len(corpo):
            return self._errore(400, "badRequest", "INVALID_ARGUMENT")
        fid = s["id"]
        if fid is None:
            fid = self.nuovo_id()
            self.file[fid] = {"name": s["meta"]["name"], "mimeType": s["meta"].get("mimeType") or s["tipo"],
                              "parents": s["meta"].get("parents", []), "trashed": False, "visibile": True}
        f = self.file[fid]
        f["data"] = bytes(corpo)
        f["modifiedTime"] = self.adesso()
        if "name" in s["meta"]:
            f["name"] = s["meta"]["name"]
        return 200, {"kind": "drive#file", "id": fid, "name": f["name"], "mimeType": f["mimeType"]}
