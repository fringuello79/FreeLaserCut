# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.25.0: una richiesta del telefono che FreeLaserCut rifiuta riceve sempre il suo motivo. Prima si rispondeva
senza leggere il resto della richiesta: chiudendo, la connessione cadeva (su Windows quasi sempre con le foto) e il
telefono vedeva un errore di rete.

A rifiuti con corpo vuoto, piccolo e grande; B richieste buone come prima; C chi non ha il codice giusto: tetto basso;
D chi dichiara più di quello che manda non blocca il programma; X guasto voluto.
Uso: python tests/test_v240_telefono_rifiuti.py
"""
import os
import socket
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from freelasercut import phone  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, "" if cond else info, flush=True)


arrivate = []
nome = next(v for k, v in vars(phone).items() if isinstance(v, type) and hasattr(v, "new_token") and hasattr(v, "urls"))
srv = nome(state=dict, frame=None, pause=lambda: (True, "ok"), stop=lambda: (True, "ok"),
           photo=lambda d: arrivate.append(len(d)) or "ricevuta", port=18650, host="127.0.0.1",
           plate=lambda d: arrivate.append(len(d)) or "ricevuta", move=lambda k, d: (True, "mosso"))
srv.start()


def manda(path, corpo=b"", capo=True, token=None, dichiarati=None, attesa=12):
    """-> (codice della risposta o 0 se la connessione è caduta, secondi). Il corpo si manda tutto, come fa un telefono."""
    t0 = time.time()
    s = socket.create_connection(("127.0.0.1", srv.port), timeout=attesa)
    n = len(corpo) if dichiarati is None else dichiarati
    testa = (f"POST /{token or srv.token}/{path} HTTP/1.1\r\nHost: x\r\nContent-Length: {n}\r\n"
             + (f"{phone.HEADER}: 1\r\n" if capo else "") + "\r\n").encode()
    try:
        s.sendall(testa)
        s.sendall(corpo)
        dati = b""
        while True:
            pezzo = s.recv(65536)
            if not pezzo:
                break
            dati += pezzo
        return int(dati.split(b" ")[1]), time.time() - t0
    except (OSError, IndexError):
        return 0, time.time() - t0
    finally:
        s.close()


foto = b"\xff\xd8" + bytes(6 * 1024 * 1024)
print("--- A rifiuti")
for etichetta, corpo in (("vuoto", b""), ("piccolo", b"x" * 300), ("foto da 6 MB", foto)):
    for giro in range(5):
        r = manda("foto-piano", corpo, capo=False)[0]
        if r != 403:
            break
    check(f"A1 senza l'intestazione, corpo {etichetta}: 403 con il motivo, cinque volte su cinque", r == 403, r)
check("A2 indirizzo che non esiste, con una foto: 404", manda("boh", foto)[0] == 404)
grande = bytes(phone.MAX_PHOTO + 1000)
check("A3 foto troppo grande: 413, non «errore di rete»", manda("foto-test", grande, attesa=30)[0] == 413)
check("A4 comando della testa troppo lungo: 413", manda("muovi", b"x" * 200000)[0] == 413)
check("A5 comando storto: 400", manda("muovi", b"[1, 2]")[0] == 400)
check("A6 nessuna delle foto rifiutate è arrivata al programma", arrivate == [], arrivate)

print("--- B richieste buone")
check("B1 foto del piano e del test: 200, tutte intere", manda("foto-piano", foto)[0] == 200
      and manda("foto-test", foto)[0] == 200 and arrivate == [len(foto)] * 2, arrivate)
check("B2 pausa, stop e movimento", manda("pausa")[0] == 200 and manda("stop", b"{}")[0] == 200
      and manda("muovi", b'{"dx": 1}')[0] == 200)

print("--- C codice sbagliato")
check("C1 corpo piccolo: 404", manda("foto-piano", b"x" * 500, token="sbagliato")[0] == 404)
r, t = manda("foto-piano", bytes(40 * 1024 * 1024), token="sbagliato")
check("C2 corpo enorme: non lo si legge tutto (risposta o chiusura, subito)", r in (0, 404) and t < 6, (r, t))

print("--- D lunghezza falsa")
r, t = manda("boh", b"x" * 100, dichiarati=5 * 1024 * 1024)
check("D1 dichiara 5 MB e ne manda 100 byte: risponde entro pochi secondi", r == 404 and t < 6, (r, t))
check("D2 e il programma continua a rispondere", manda("pausa")[0] == 200)

print("--- X guasto voluto")
H = srv.httpd.RequestHandlerClass
vero = H._svuota
H._svuota = lambda self: setattr(self, "_resta", 0)
esiti = [manda("foto-piano", foto, capo=False)[0] for _ in range(12)]
check("X1 senza leggere il resto (com'era): la connessione cade, la prova A se ne accorge", 0 in esiti, esiti)
H._svuota = vero
print(f"{sum(results)}/{len(results)} superati", flush=True)
os._exit(0 if all(results) else 1)
