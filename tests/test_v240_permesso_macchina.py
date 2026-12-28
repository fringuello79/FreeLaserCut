# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.25.0: dal collegamento MCP i comandi della macchina sono un permesso a parte, spento di serie.

A senza permesso: ogni azione che collega, muove o cambia qualcosa è rifiutata; leggere, pausa e Stop no;
B la casella nella finestra; i file di scelta di prima valgono «no»; accendere e spegnere il collegamento la conserva;
C con il permesso: domanda sullo schermo, sì, no, dieci minuti, scadenza, una domanda alla volta;
D mentre la domanda è aperta: collegamento spento, permesso tolto, piano cambiato, lavoro partito -> niente movimento;
E un movimento vero sul simulatore; F codici d'errore e stato con il programma chiuso; X guasti voluti.
Uso: python tests/test_v240_permesso_macchina.py [banco]
"""
import json
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME", "USERPROFILE"):
    os.environ[_k] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(TMP, "prova.ini")
os.environ["FLC_UI"] = sys.argv[1] if len(sys.argv) > 1 else "classica"
os.environ["FLC_LANG"] = "it"
os.environ["FLC_NO_FIRST_RUN"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from _uscita import esci  # noqa: E402
from freelasercut import mcp_server, remote  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.ui.dialogs_claude import ClaudeDialog  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{os.environ['FLC_UI']}] " + name, "" if cond else info, flush=True)


def pompa(s=0.05):
    t = time.time()
    while time.time() - t < s:
        app.processEvents()
        time.sleep(0.005)


def finche(fn, t=20):
    t0 = time.time()
    while time.time() - t0 < t and not fn():
        pompa(0.02)
    return bool(fn())


w = MainWindow()
w.show()
pompa(0.3)
rs = w.remote


def cmd(action, **a):
    return rs.handle(json.dumps({"token": rs.token, "cmd": "machine", "args": dict(a, action=action)}).encode())


fatti = []
vera = remote.RemoteServer._macchina
remote.RemoteServer._macchina = lambda self, action, *a: fatti.append((action,) + a) or {"done": action}
TUTTE = {"setting": dict(x=27, y=2), "connect": {}, "disconnect": {}, "home": {}, "unlock": {}, "goto": dict(x=10, y=20),
         "frame": {}, "resume": {}, "air_on": {}, "air_off": {}, "start_job": {}}

# ---------------------------------------------------------------- A
remote.scrivi_scelta(True)
for a, kw in TUTTE.items():
    fatti.clear()
    r = cmd(a, **kw)
    check(f"A senza permesso «{a}» è rifiutato e non arriva alla macchina", not r["ok"] and not fatti
          and r["code"] == "permesso_macchina" and "Permetti anche" in r["error"], r)
for a in ("console", "pause", "stop"):
    fatti.clear()
    check(f"A senza permesso «{a}» passa", cmd(a)["ok"] and fatti and fatti[0][0] == a)
r = cmd("esplodi")
check("A un'azione che non esiste è rifiutata", not r["ok"] and r["code"] == "azione", r)
check("A le azioni dichiarate sono tutte in un elenco solo", not (remote.MACCHINA_LIBERE & remote.MACCHINA_CON_PERMESSO)
      and not (remote.MACCHINA_CON_CONFERMA & (remote.MACCHINA_LIBERE | remote.MACCHINA_CON_PERMESSO))
      and set(TUTTE) == remote.MACCHINA_CON_CONFERMA | remote.MACCHINA_CON_PERMESSO)
st = rs.c_status()
check("A lo stato dice che i comandi della macchina non sono permessi", st["machine"]["commands_allowed"] is False)

# ---------------------------------------------------------------- B
with open(remote.scelta_path(), "w", encoding="utf-8") as fh:
    json.dump({"on": True}, fh)
check("B file della 0.23.19: collegamento acceso, macchina no", remote.leggi_scelta() is True and not remote.leggi_macchina())
for v in ("1", '"si"', "null", "[1]", "{"):
    with open(remote.scelta_path(), "w", encoding="utf-8") as fh:
        fh.write('{"on": true, "macchina": %s}' % v)
    check(f"B valore strano {v}: vale no", not remote.leggi_macchina())
remote.scrivi_scelta(False, macchina=False)
dlg = ClaudeDialog(rs, w)
check("B finestra: seconda casella spenta e grigia finché il collegamento è spento",
      not dlg.macchina.isChecked() and not dlg.macchina.isEnabled())
dlg.permetti.setChecked(True)
check("B acceso il collegamento la macchina resta non permessa", dlg.macchina.isEnabled() and not remote.leggi_macchina())
dlg.macchina.setChecked(True)
check("B la casella scrive il permesso senza toccare il collegamento", remote.leggi_macchina() and remote.leggi_scelta())
dlg.permetti.setChecked(False)
check("B spento il collegamento il permesso resta scritto ma non serve a niente", remote.leggi_macchina()
      and remote.leggi_scelta() is False and not rs.acceso)
dlg.permetti.setChecked(True)
dlg.close()

# ---------------------------------------------------------------- C
fatti.clear()
r = cmd("goto", x=10, y=20)
check("C macchina non collegata: lo dice subito, senza chiedere niente", not r["ok"] and r["code"] == "non_connessa"
      and rs._domanda is None, r)
w.ctl.connect_port(SIM_PORT) if hasattr(w.ctl, "connect_port") else w.ctl.connect(SIM_PORT)
check("C simulatore collegato", finche(lambda: w.ctl.connected and (w.ctl.last_status or {}).get("state")))


def premi(testo):
    b = next(b for b in rs._domanda.buttons() if b.text() == testo)
    b.click()
    pompa()


for a, kw in TUTTE.items():
    if a not in remote.MACCHINA_CON_CONFERMA:
        fatti.clear()
        check(f"C «{a}» con il permesso passa senza domanda", cmd(a, **kw)["ok"] and fatti and rs._domanda is None)
        continue
    fatti.clear()
    r = cmd(a, **kw)
    check(f"C «{a}»: chiede sullo schermo e intanto non fa niente", r["ok"] and "conferma" in r["result"]["status"]
          and rs._domanda is not None and not fatti, r)
    premi("No")
    check(f"C «{a}»: con No non parte", not fatti and rs._domanda is None)
    cmd(a, **kw)
    premi("Consenti")
    check(f"C «{a}»: con Consenti parte una volta, con i suoi valori", len(fatti) == 1 and fatti[0][0] == a
          and (a != "goto" or fatti[0][1:3] == (10.0, 20.0)), fatti)
    check(f"C «{a}»: il sì vale una volta sola", not rs.fiducia())
for kw in (dict(x="a", y=1), dict(x=None, y=1), dict(x=float("nan"), y=1), dict(x=float("inf"), y=1)):
    r = cmd("goto", **kw)
    check(f"C goto con valori sbagliati {kw}: rifiutato senza domanda", not r["ok"] and r["code"] == "argomenti"
          and rs._domanda is None, r)
for kw in (dict(x=99, y=5), dict(x=27.9, y=2), dict(x=27, y=999), dict(x=27, y="a"), dict(x=None, y=2), dict(x=27),
           dict(x=True, y=2), dict(x=27, y=float("nan"))):
    r = cmd("setting", **kw)
    check(f"C impostazione non ammessa {kw}: rifiutata subito, senza domanda", not r["ok"] and r["code"] == "argomenti"
          and rs._domanda is None, r)
    if rs._domanda is not None:
        premi("No")
cmd("setting", x=27, y=2)
check("C la domanda dell'impostazione dice numero e valore che verranno scritti", "$27" in rs._domanda.text()
      and " 2." in rs._domanda.text().replace(" 2\n", " 2.").replace(" 2.\n", " 2."), rs._domanda.text())
premi("No")
cmd("goto", x=1, y=2)
check("C la domanda dice dove va la testa", "X 1, Y 2 mm" in rs._domanda.text(), rs._domanda.text())
check("C il pulsante già scelto è No", rs._domanda.defaultButton().text() == "No")
r = cmd("home")
check("C una domanda alla volta", not r["ok"] and r["code"] == "conferma_aperta", r)
fatti.clear()
check("C con la domanda aperta lo Stop passa", cmd("stop")["ok"] and fatti[0][0] == "stop")
fatti.clear()
rs._domanda.reject()
pompa()
check("C chiusa senza scegliere: vale no", not fatti and rs._domanda is None)
remote.CONFERMA_S, prima = 0.15, remote.CONFERMA_S
_int = int
cmd_ok = None
try:
    remote.CONFERMA_S = 0
    cmd("home")
    pompa(0.3)
    check("C senza risposta la domanda si chiude da sola e non parte niente", rs._domanda is None and not fatti)
finally:
    remote.CONFERMA_S = prima
cmd("home")
premi("Consenti per 10 minuti")
fatti.clear()
check("C per dieci minuti non chiede più", rs.fiducia() and cmd("goto", x=3, y=4)["ok"] and fatti and rs._domanda is None)
for a in ("setting", "resume"):  # la scheda e il laser che si riaccende: si chiede ogni volta
    fatti.clear()
    cmd(a, **TUTTE[a])
    check(f"C «{a}»: chiede anche in quei dieci minuti, e senza offrirne altri dieci", rs._domanda is not None
          and not fatti and [b.text() for b in rs._domanda.buttons()].count("Consenti per 10 minuti") == 0)
    premi("No")
    check(f"C «{a}»: con No non parte e i dieci minuti restano per i movimenti", not fatti and rs.fiducia())
rs._fiducia_fino = time.monotonic() - 1
fatti.clear()
cmd("goto", x=3, y=4)
check("C passati i dieci minuti torna a chiedere", rs._domanda is not None and not fatti)
premi("No")

# ---------------------------------------------------------------- D
fatti.clear()
cmd("home")
box = rs._domanda
w.imposta_collegamento_claude(False)
pompa()
check("D collegamento spento con la domanda aperta: si chiude, niente movimento", rs._domanda is None and not fatti)
w.imposta_collegamento_claude(True)
cmd("home")
premi("Consenti per 10 minuti")
w.imposta_collegamento_claude(False)
w.imposta_collegamento_claude(True)
check("D spegnere il collegamento toglie anche i dieci minuti", not rs.fiducia())
fatti.clear()
cmd("home")
remote.scrivi_scelta(True, macchina=False)
premi("Consenti")
check("D permesso tolto mentre la domanda è aperta: il sì non vale", not fatti)
remote.scrivi_scelta(True, macchina=True)
from freelasercut.core.document import RectShape  # noqa: E402

w.editor.doc.shapes.append(RectShape(20, 20, layer=1))
rs.c_plate("new", name="Due")
w.editor.set_plate(0)
fatti.clear()
cmd("frame")
w.editor.set_plate(1)
premi("Consenti")
check("D Contorno: piano cambiato nel frattempo, non parte", not fatti)
cmd("frame")
premi("Consenti")
check("D Contorno sullo stesso piano: parte", [f[0] for f in fatti] == ["frame"])
remote.RemoteServer._macchina = vera
w.editor.set_plate(0)
mandate = []
w.ctl.line_sent.connect(mandate.append)
cmd("home")
type(w.ctl).job_active_vero = None
job = type(w.ctl).__dict__.get("job_active")
try:
    if isinstance(job, property):
        type(w.ctl).job_active = property(lambda s: True)
    else:
        w.ctl.job_active = True
    mandate.clear()
    premi("Consenti")
    check("D lavoro partito mentre la domanda era aperta: niente homing", not [m for m in mandate if "$H" in str(m)], mandate)
finally:
    if isinstance(job, property):
        type(w.ctl).job_active = job
    else:
        w.ctl.job_active = False

# ---------------------------------------------------------------- E
cmd("home")
premi("Consenti")
check("E homing vero sul simulatore dopo il sì", finche(lambda: w.ctl.homed and (w.ctl.last_status or {}).get("state") == "Idle"))
cmd("goto", x=50, y=60)
pompa(0.3)
h0 = w.canvas.head_pos()
premi("Consenti")
ok = finche(lambda: (h := w.canvas.head_pos()) is not None and abs(h.x() - 50) < 0.1 and abs(h.y() - 60) < 0.1)
check("E la testa arriva a X 50 Y 60 dopo il sì", ok, w.canvas.head_pos())

# ---------------------------------------------------------------- F
r = rs.handle(b'{"token": "x", "cmd": "status"}')
check("F codice d'errore: chiave sbagliata", r["code"] == "chiave", r)
check("F richiesta che non è un oggetto: rifiutata", rs.handle(b"[1]")["code"] == "richiesta")
check("F comando sconosciuto", rs.handle(json.dumps({"token": rs.token, "cmd": "boh"}).encode())["code"] == "comando")
check("F argomenti sbagliati", rs.handle(json.dumps({"token": rs.token, "cmd": "status", "args": {"z": 1}}).encode())["code"]
      == "argomenti")
aperto = []
vl, vi = mcp_server._launch, mcp_server._info
mcp_server._launch = lambda: aperto.append(1)
mcp_server._info = lambda: None
r = mcp_server.call("status", {})
check("F stato con il programma chiuso: lo dice e non lo apre", r["ok"] and r["result"]["running"] is False and not aperto, r)
mcp_server._info = lambda: {"port": 1, "token": "x"}
r = mcp_server.call("status", {})
check("F stato con un file rimasto da una copia chiusa male: uguale", r["ok"] and not aperto, r)
mcp_server._launch, mcp_server._info = vl, vi
t = mcp_server._tool_result({"ok": False, "error": "no", "code": "permesso_macchina"})
check("F il codice arriva a chi legge", t["isError"] and "[permesso_macchina]" in t["content"][0]["text"], t)

# ---------------------------------------------------------------- X
remote.RemoteServer._macchina = lambda self, action, *a: fatti.append(action) or {"done": action}
# la calibrazione della telecamera muove la testa e accende il laser: sta dietro lo stesso permesso
def camera(action):
    return rs.handle(json.dumps({"token": rs.token, "cmd": "camera", "args": {"action": action}}).encode())


class _Metodo:
    def findData(self, _m):
        return -1


class _Pannello:
    src, method, model, saved, autocam = object(), _Metodo(), None, None, None
    partite = 0

    def calibrate(self):
        _Pannello.partite += 1


vero_pannello = w.camera
w.camera = _Pannello()
remote.scrivi_scelta(True, macchina=False)
r = camera("calibrate")
pompa(0.3)
check("G calibrazione della telecamera senza il permesso della macchina: rifiutata e non parte", not r["ok"]
      and r["code"] == "permesso_macchina" and _Pannello.partite == 0, r)
remote.scrivi_scelta(True, macchina=True)
r = camera("calibrate")
pompa(0.3)
check("G con il permesso si apre la procedura sullo schermo (le conferme restano alla persona)", r["ok"]
      and _Pannello.partite == 1, r)
w.camera = vero_pannello
remote.scrivi_scelta(True, macchina=False)
buono = remote.permesso_macchina
remote.permesso_macchina = lambda: True
fatti.clear()
cmd("connect")
check("X guasto voluto: permesso ignorato, le prove A se ne accorgono", bool(fatti))
remote.permesso_macchina = buono
remote.RemoteServer._macchina = vera

print(f"{sum(results)}/{len(results)} superati")
w.ctl.disconnect_port() if hasattr(w.ctl, "disconnect_port") else None
esci(0 if all(results) else 1)
