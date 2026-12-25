# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19: collegamento con Claude (MCP) spento di serie (decisione di Ale del 19/12/2026).

A avvio pulito: nessuna porta in ascolto, nessun remote.json, scelta «spento» scritta; i comandi interni restano.
B accendere dalla finestra «Collega a Claude»: porta solo 127.0.0.1, remote.json con la chiave, chiave sbagliata
  respinta, comandi veri sulla rete; spegnere: porta chiusa, connessione aperta chiusa, file tolto, chiave cambiata.
C la scelta resta al riavvio (acceso → acceso, spento → spento).
D chi l'aveva già usato (diario mcp.log o configurazione di Claude): al primo avvio resta acceso e gli si chiede
  una volta; «Spegnilo» spegne, «Tienilo acceso» tiene, finestra chiusa senza scegliere = si richiede la volta dopo.
E server MCP: con il collegamento spento risponde chiaro e NON apre FreeLaserCut; acceso e chiuso lo apre come prima.
X guasti voluti.
Uso: python tests/test_v2319_mcp_spento.py
"""
import json
import os
import socket
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME"):
    os.environ[_k] = TMP
os.environ["HOME"] = TMP  # niente configurazioni vere di Claude Code di chi fa girare la prova
os.environ["USERPROFILE"] = TMP  # su Windows «~» è questa
os.environ["FLC_SETTINGS_INI"] = os.path.join(TMP, "prova.ini")
os.environ["FLC_LANG"] = "it"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
from freelasercut import mcp_server, remote  # noqa: E402
from freelasercut.profile import config_dir  # noqa: E402
from freelasercut.ui import dialogs_claude  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

CFG = config_dir()


def porta_aperta(port):
    if not port:
        return False
    try:
        socket.create_connection(("127.0.0.1", int(port)), timeout=1).close()
        return True
    except OSError:
        return False


def in_ascolto_su_47321():
    return any(porta_aperta(p) for p in (remote.PORT, remote.PORT + 1, remote.PORT + 2))


def pompa(ms=300):
    t = QTimer()
    t.setSingleShot(True)
    t.start(ms)
    while t.isActive():
        app.processEvents()


def apri():
    w = MainWindow()
    app.processEvents()
    return w


def chiudi(w):
    w.editor.dirty = False
    w.close()
    w.deleteLater()
    app.processEvents()


def pulisci():
    for n in ("mcp.json", "remote.json", "mcp.log"):
        try:
            os.remove(os.path.join(CFG, n))
        except OSError:
            pass


def rete(port, token, cmd, args=None):
    with socket.create_connection(("127.0.0.1", int(port)), timeout=5) as s:
        s.sendall((json.dumps({"token": token, "cmd": cmd, "args": args or {}}) + "\n").encode())
        buf = b""
        while not buf.endswith(b"\n"):
            pompa(20)
            try:
                s.settimeout(0.05)
                c = s.recv(1 << 16)
            except socket.timeout:
                continue
            if not c:
                break
            buf += c
    return json.loads(buf.decode())


def in_parallelo(fn):
    """Il server MCP è un altro programma: qui gira in un filo a parte, mentre FreeLaserCut risponde."""
    import threading
    out = {}
    th = threading.Thread(target=lambda: out.setdefault("r", fn()))
    th.start()
    while th.is_alive():
        pompa(20)
    return out["r"]


# ------------------------------------------------------------------ A
pulisci()
w = apri()
pompa(400)
check("A1 avvio pulito: il server non ascolta", w.remote is not None and not w.remote.acceso and w.remote.port is None,
      (w.remote and w.remote.port))
check("A2 nessuna porta 47321-47323 aperta", not in_ascolto_su_47321())
check("A3 nessun remote.json", not os.path.exists(remote.info_path()))
check("A4 la scelta «spento» è scritta (il server MCP la legge)", remote.leggi_scelta() is False)
check("A5 i comandi interni ci sono ancora (stessi metodi di prima)", w.remote.c_status()["ok"] if isinstance(
    w.remote.c_status(), dict) and "ok" in w.remote.c_status() else bool(w.remote.c_status()))

# ------------------------------------------------------------------ B dalla finestra
dlg = dialogs_claude.ClaudeDialog(w.remote, w)
check("B1 la finestra mostra la casella spenta e lo dice", not dlg.permetti.isChecked() and "Spento" in dlg.state.text(),
      dlg.state.text())
dlg.permetti.setChecked(True)
pompa(200)
info = remote.read_info()
check("B2 casella accesa: il server ascolta e scrive remote.json con la sua porta e la chiave",
      w.remote.acceso and info and info["port"] == w.remote.port and info["token"] == w.remote.token
      and porta_aperta(w.remote.port), info)
check("B3 la scelta «acceso» è scritta", remote.leggi_scelta() is True)
check("B4 il server ascolta solo sull'indirizzo locale", w.remote.server.serverAddress().toString() == "127.0.0.1",
      w.remote.server.serverAddress().toString())
check("B5 chiave sbagliata respinta (sulla rete)", not rete(w.remote.port, "x" * 32, "status")["ok"])
r = rete(w.remote.port, w.remote.token, "list_layers")
check("B6 con la chiave giusta i comandi funzionano come prima", r.get("ok"), r)
check("B7 il testo dice acceso e la porta", "Acceso" in dlg.state.text() and str(w.remote.port) in dlg.state.text())
porta, chiave = w.remote.port, w.remote.token
aperta = socket.create_connection(("127.0.0.1", porta), timeout=2)
pompa(200)
dlg.permetti.setChecked(False)
pompa(300)
aperta.settimeout(2)
try:
    chiusa = aperta.recv(10) == b""
except OSError:
    chiusa = True
aperta.close()
check("B8 casella spenta: porta chiusa", not porta_aperta(porta) and not w.remote.acceso)
check("B9 la connessione aperta da prima viene chiusa", chiusa)
check("B10 remote.json tolto e chiave cambiata", not os.path.exists(remote.info_path()) and w.remote.token != chiave)
check("B11 la scelta «spento» è scritta", remote.leggi_scelta() is False)
dlg.close()

# «Configura Claude per desktop» accende il collegamento (chi configura vuole usarlo)
dlg = dialogs_claude.ClaudeDialog(w.remote, w)
vero_install, vero_info = dialogs_claude.install, QMessageBox.information
dialogs_claude.install = lambda: [os.path.join(TMP, "finto.json")]
QMessageBox.information = staticmethod(lambda *a, **k: None)
try:
    dlg._install()
finally:
    dialogs_claude.install, QMessageBox.information = vero_install, vero_info
check("B12 dopo «Configura Claude per desktop» il collegamento è acceso e la casella lo mostra",
      w.remote.acceso and dlg.permetti.isChecked() and remote.leggi_scelta() is True)
dlg.close()
chiudi(w)
check("B13 chiudendo FreeLaserCut: porta chiusa e remote.json tolto", not os.path.exists(remote.info_path())
      and not porta_aperta(porta))

# ------------------------------------------------------------------ C la scelta resta
w = apri()
pompa(300)
check("C1 riavvio dopo «acceso»: ascolta da solo", w.remote.acceso and porta_aperta(w.remote.port))
w.imposta_collegamento_claude(False)
chiudi(w)
w = apri()
pompa(300)
check("C2 riavvio dopo «spento»: non ascolta", not w.remote.acceso and not in_ascolto_su_47321())
chiudi(w)

# ------------------------------------------------------------------ D chi l'aveva già usato
chieste = []


def finta_domanda(risposta):
    def esegui(box):
        chieste.append(box.text())
        bottoni = {b.text(): b for b in box.buttons()}
        box._scelto = bottoni.get(risposta)
        return 0
    return esegui


vero_exec, vero_clicked = QMessageBox.exec, QMessageBox.clickedButton
QMessageBox.exec = lambda self: finta_domanda(self.property("risposta_prova"))(self)
QMessageBox.clickedButton = lambda self: getattr(self, "_scelto", None)


def con_risposta(risposta):
    vero_init = QMessageBox.__init__

    def init(self, *a, **k):
        vero_init(self, *a, **k)
        self.setProperty("risposta_prova", risposta)
    QMessageBox.__init__ = init
    return vero_init


try:
    for risposta, atteso, sigla in (("Spegnilo", False, "D2"), ("Tienilo acceso", True, "D3"), (None, None, "D4")):
        pulisci()
        with open(os.path.join(CFG, "mcp.log"), "w", encoding="utf-8") as fh:
            fh.write("2026-12-10 10:00:00 tools/call flc_status\n")
        prima = len(chieste)
        vero_init = con_risposta(risposta)
        try:
            w = apri()
            acceso_subito = w.remote.acceso
            pompa(3600)
        finally:
            QMessageBox.__init__ = vero_init
        if sigla == "D2":
            check("D1 chi l'aveva già usato: al primo avvio resta acceso (niente spento di colpo)", acceso_subito)
        domandato = len(chieste) == prima + 1 and "Claude" in chieste[-1]
        if atteso is None:
            check("D4 finestra chiusa senza scegliere: resta acceso, nessuna scelta scritta (si richiede la volta dopo)",
                  domandato and w.remote.acceso and remote.leggi_scelta() is None)
        else:
            check(f"{sigla} domanda fatta una volta; risposta «{risposta}»: collegamento {'acceso' if atteso else 'spento'}",
                  domandato and w.remote.acceso is atteso and remote.leggi_scelta() is atteso, (len(chieste), prima))
        chiudi(w)
    # dopo una risposta non si chiede più
    pulisci()
    remote.scrivi_scelta(True)
    with open(os.path.join(CFG, "mcp.log"), "w", encoding="utf-8") as fh:
        fh.write("x\n")
    prima = len(chieste)
    w = apri()
    pompa(3600)
    check("D5 con una scelta già fatta non si chiede più", len(chieste) == prima and w.remote.acceso)
    chiudi(w)
    # configurazione di Claude per desktop con «freelasercut» (senza diario): conta come già usato
    pulisci()
    cfg = os.path.join(TMP, "Claude", "claude_desktop_config.json")
    os.makedirs(os.path.dirname(cfg), exist_ok=True)
    with open(cfg, "w", encoding="utf-8") as fh:
        json.dump({"mcpServers": {"freelasercut": {"command": "x"}}}, fh)
    check("D6 configurazione di Claude per desktop con «freelasercut»: già usato", remote.gia_usato())
    os.remove(cfg)
    with open(os.path.join(TMP, ".claude.json"), "w", encoding="utf-8") as fh:
        json.dump({"projects": {"/x": {"mcpServers": {"freelasercut": {}}}}}, fh)
    check("D7 Claude Code con «freelasercut» in un progetto: già usato", remote.gia_usato())
    os.remove(os.path.join(TMP, ".claude.json"))
    check("D8 nessuna traccia: non usato", not remote.gia_usato())
finally:
    QMessageBox.exec, QMessageBox.clickedButton = vero_exec, vero_clicked

# ------------------------------------------------------------------ E server MCP
aperture = []
vero_launch = mcp_server._launch
mcp_server._launch = lambda: aperture.append(1)
try:
    pulisci()
    r = mcp_server.call("status", {}, timeout=2)
    check("E1 scelta mai fatta e FreeLaserCut chiuso: risposta chiara, FreeLaserCut non viene aperto",
          not r["ok"] and "spento" in r["error"] and "Collega a Claude" in r["error"] and not aperture, (r, aperture))
    remote.scrivi_scelta(False)
    r = mcp_server.call("status", {}, timeout=2)
    check("E2 collegamento spento: stessa risposta, nessuna apertura", not r["ok"] and "spento" in r["error"] and not aperture)
    with open(remote.info_path(), "w", encoding="utf-8") as fh:  # file rimasto da una copia chiusa male
        json.dump({"port": 1, "token": "x", "pid": 1}, fh)
    r = mcp_server.call("status", {}, timeout=2)
    check("E3 spento con un remote.json vecchio: niente apertura e risposta «spento»",
          not r["ok"] and "spento" in r["error"] and not aperture, (r, aperture))
    os.remove(remote.info_path())
    remote.scrivi_scelta(True)
    mcp_server.time.sleep, vero_sleep = (lambda s: None), mcp_server.time.sleep
    t0 = mcp_server.time.time
    passi = iter(range(0, 10000, 50))
    mcp_server.time.time = lambda: next(passi)
    try:
        r = mcp_server.call("list_layers", {}, timeout=2)
    finally:
        mcp_server.time.sleep, mcp_server.time.time = vero_sleep, t0
    check("E4 acceso e FreeLaserCut chiuso: il server MCP lo apre come prima", aperture == [1] and not r["ok"], aperture)
    w = apri()
    pompa(300)
    aperture.clear()
    r = in_parallelo(lambda: mcp_server.call("list_layers", {}, timeout=5, launch=False))
    check("E5 acceso e aperto: i comandi di Claude arrivano (dal server MCP vero)", r.get("ok"), r)
    w.imposta_collegamento_claude(False)
    r = in_parallelo(lambda: mcp_server.call("list_layers", {}, timeout=5))
    check("E6 spento mentre FreeLaserCut è aperto: risposta «spento», non viene riaperto né riacceso",
          not r["ok"] and "spento" in r["error"] and not aperture and not w.remote.acceso, (r, aperture))
    chiudi(w)
finally:
    mcp_server._launch = vero_launch

# ------------------------------------------------------------------ X guasti voluti
pulisci()
vero = remote.RemoteServer.__init__


def parte_sempre(self, win, ascolta=False):
    vero(self, win, True)


remote.RemoteServer.__init__ = parte_sempre
try:
    w = apri()
    pompa(200)
    check("X1 guasto: server che parte comunque — A1/A2 se ne accorgono", w.remote.acceso and in_ascolto_su_47321())
    chiudi(w)
finally:
    remote.RemoteServer.__init__ = vero
pulisci()
w = apri()
w.imposta_collegamento_claude(True)
vero_togli = remote._togli_info
remote._togli_info = lambda: None
try:
    w.imposta_collegamento_claude(False)
    check("X2 guasto: file lasciato con il server spento — B10 se ne accorge", os.path.exists(remote.info_path()))
finally:
    remote._togli_info = vero_togli
    vero_togli()
chiudi(w)
vera_scelta = mcp_server._scelta
mcp_server._scelta = lambda: True  # guasto: il server MCP non guarda la scelta
mcp_server._launch = lambda: aperture.append(1)
aperture.clear()
remote.scrivi_scelta(False)
mcp_server.time.sleep, vero_sleep = (lambda s: None), mcp_server.time.sleep
passi = iter(range(0, 10000, 50))
t0 = mcp_server.time.time
mcp_server.time.time = lambda: next(passi)
try:
    mcp_server.call("list_layers", {}, timeout=2)
finally:
    mcp_server._scelta, mcp_server._launch = vera_scelta, vero_launch
    mcp_server.time.sleep, mcp_server.time.time = vero_sleep, t0
check("X3 guasto: server MCP che ignora la scelta riapre FreeLaserCut — E2 se ne accorge", aperture == [1])

ok = sum(results)
print(f"\n{ok}/{len(results)} controlli superati")
sys.exit(0 if ok == len(results) else 1)
