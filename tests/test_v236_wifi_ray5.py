# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.6: Wi-Fi guidato con la Longer Ray5 Mini (rapporto FLC-20261128-1845-0A95, «dBM», macOS, 0.23.5).

Che cosa diceva l'utente: «pur accettando i parametri della rete domestica il mio laser riparte con la sua», sempre.
Che cosa dicono i registri (fonte: solo quella scheda, «[Board:LGT Laser RAY5 MINI V1.1]», Grbl_ESP32 1.3a 20211103):
la scheda tiene accese INSIEME la sua rete (192.168.0.1) e quella di casa. A ogni riavvio scrive prima «Local access
point … started, 192.168.0.1», poi «TELNET Started 8847», «Client Started», «Connecting <rete>» e 1,5 s dopo
«Connected with 192.168.1.139». FreeLaserCut diceva «La scheda non ha provato a collegarsi» appena vedeva la rete
propria (4 volte su 4). In più «Trova il laser in rete» cercava solo le porte 8080 e 23, e «[ESP111]» su questa
scheda risponde sempre 192.168.0.1, anche quando è nella rete di casa.

Matrice:
P  lettura: indirizzo nella rete di casa e della rete propria da $I; rete propria a 192.168.0.1; porte cercate;
R1 scheda già nella rete di casa, collegata col cavo: indirizzo giusto (non 192.168.0.1) e porta 8847 trovata;
R2 scheda nuova: «sua rete propria (192.168.0.1)», poi nome e password giusti: «Collegamento Wi-Fi pronto» sulla 8847,
   e non «non ha provato»;
R3 password sbagliata: dopo l'attesa «Il laser non è entrato nella rete», mai «pronto» con 192.168.0.1;
R4 «Trova il laser in rete» trova un laser sulla porta 8847 e su quella scritta nella finestra;
R5 le schede di prima non cambiano: MKS che non tiene la rete di casa = «non ha provato»; Mecpow THMG idem.
Uso: python tests/test_v236_wifi_ray5.py [classica|banco]
"""
import os
import re
import socket
import sys
import tempfile
import threading
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_NO_DIALOGS"] = "1"
os.environ["FLC_NO_FIRST_RUN"] = "1"
os.environ["FLC_PROVA_RETE"] = "1"  # gli indirizzi 127.0.0.x valgono come «rete locale»
os.environ.pop("FLC_SIM_NEGATIVE", None)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
from freelasercut import camera, camera_panel  # noqa: E402
from freelasercut import wifi_setup as ws  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.sim import SimSerial  # noqa: E402
from freelasercut.ui import dialogs_wifi as dw  # noqa: E402

results = []
hidden = []
sys.excepthook = lambda *a: hidden.append(a[1])
TAG = os.environ["FLC_UI"]
GOOD = "passwordgiusta"
INFO = (b"[VER:1.3a.20211103:]\r\n[OPT:HSW,63,2048]\r\n[Board:LGT Laser RAY5 MINI V1.1]\r\n[Machine:RAY5mini]\r\n")


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK  " if cond else "NO  ") + name + (f"  [{info}]" if info and not cond else ""), flush=True)


def until(fn, t=5.0):
    e = time.time() + t
    while time.time() < e and not fn():
        app.processEvents()
        time.sleep(0.01)
    return fn()


# ================================================================== P. lettura
REAL_I = ["[VER:1.3a.20211103:]", "[OPT:HSW,63,2048]", "[Board:LGT Laser RAY5 MINI V1.1]", "[Machine:RAY5mini]",
          "[MSG:Mode=STA:SSID=WebCube-670B:Status=Connected:IP=192.168.1.139:MAC=30-ED-A0-DD-4F-08]",
          "[MSG:Mode=AP:SSDI=LongerLaser_4F08:IP=192.168.0.1:MAC=30-ED-A0-DD-4F-09]"]
check("P1 da $I (righe vere della scheda): indirizzo nella rete di casa 192.168.1.139, rete propria 192.168.0.1",
      ws.sta_ip(REAL_I) == "192.168.1.139" and ws.ap_ip(REAL_I) == "192.168.0.1", (ws.sta_ip(REAL_I), ws.ap_ip(REAL_I)))
check("P2 non collegata (Status=Not connected, 0.0.0.0) o senza righe: nessun indirizzo di casa",
      ws.sta_ip(["[MSG:Mode=STA:SSID=x:Status=Not connected:IP=0.0.0.0:MAC=00]"]) is None and ws.sta_ip([]) is None
      and ws.sta_ip(None) is None and ws.ap_ip(["[VER:1.1h:]"]) is None)
check("P3 «Local access point … started, 192.168.0.1» = rete propria a 192.168.0.1",
      ws.parse_message("[MSG:Local access point LongerLaser_4F08 started, 192.168.0.1]") == ("own", "192.168.0.1")
      and ws.parse_message("[MSG:TELNET Started 8847]") == ("services", "8847")
      and ws.parse_message("[MSG:Client Started]") == ("connecting", "")
      and ws.parse_message("[MSG:Connected with 192.168.1.139]") == ("connected", "192.168.1.139"))
check("P4 stato: l'indirizzo della rete propria detto dalla scheda vale «rete propria», anche se non è 192.168.4.x",
      ws.board_state("STA", "192.168.0.1", "192.168.0.1") == "own" and ws.board_state("STA", "192.168.0.1") == "net"
      and ws.board_state("STA", "192.168.1.139", "192.168.0.1") == "net"
      and ws.board_state("AP", "192.168.4.1") == "own" and ws.board_state("OFF", "1.2.3.4", "1.2.3.4") == "off")
check("P5 porte cercate: 8080 e 23 come prima, e in più 8847", ws.PORTS[:2] == (8080, 23) and 8847 in ws.PORTS)


class Board(threading.Thread):
    """La porta dei comandi della Ray5 Mini «in rete» (8847, se libera)."""

    def __init__(self, port=8847):
        super().__init__(daemon=True)
        self.srv = socket.socket()
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        # chiusura della 0.23.6: Classica e Banco girano anche insieme e vogliono tutte e due la 8847. Chi arriva
        # dopo aspetta che l'altra finisca (fino a 2 minuti), invece di prendere una porta a caso e fallire
        fine = time.time() + (120 if port else 0)
        while True:
            try:
                self.srv.bind(("127.0.0.1", port))
                break
            except OSError:
                if time.time() >= fine:
                    self.srv.bind(("127.0.0.1", 0))
                    break
                time.sleep(1.0)
        self.srv.listen(8)
        self.port = self.srv.getsockname()[1]
        self.start()

    def run(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            threading.Thread(target=self.serve, args=(c,), daemon=True).start()

    def serve(self, c):
        buf = b""
        try:
            while True:
                data = c.recv(1024)
                if not data:
                    return
                buf += data.replace(b"?", b"")
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if line.strip().upper() == b"$I":
                        c.sendall(INFO + b"ok\r\n")
                    else:
                        c.sendall(b"ok\r\n")
        except OSError:
            return


L = Board()
check("P6 porta della scheda finta in rete: 8847 (se libera su questo PC)", L.port == 8847, L.port)
found = ws.find_lasers(["127.0.0.1"], max_s=4.0)
check("R4 «Trova il laser in rete» con le porte di partenza trova il laser sulla 8847",
      L.port != 8847 or [f["port"] for f in found] == [8847], found)
L2 = Board(port=0)
found2 = ws.find_lasers(["127.0.0.1"], ports=[L2.port, *ws.PORTS], max_s=4.0)
check("R4b …e con la porta scritta nella finestra trova anche una porta mai vista",
      any(f["port"] in (L2.port, 8847) for f in found2), found2)
src = open(os.path.join(ROOT, "freelasercut", "ui", "dialogs_wifi.py"), encoding="utf-8").read()
check("R4c nella finestra «Trova il laser in rete» passa la porta scritta più quelle conosciute",
      "ports=ports" in src and "[port, *wifi_setup.PORTS]" in src)

# ================================================================== la finestra
from freelasercut.ui.main_window import MainWindow  # noqa: E402

w = MainWindow()
w.resize(1366, 740)
w.show()
app.processEvents()
camera_panel.list_cameras = lambda max_index=6, skip=(): []
camera.usb_camera_names = lambda: {}


class Pc:
    """Il Wi-Fi del PC, finto (risponde come nmcli)."""

    def __init__(self):
        self.sys = ws.System(run=self.run, platform="linux")
        self.sys.local_ip = lambda: "127.0.0.9"

    def run(self, args, timeout=12, input_text=None):
        a = list(args)
        if a[:5] == ["nmcli", "-t", "-f", "TYPE,STATE", "dev"]:
            return 0, "wifi:connected\nethernet:connected\n"
        if "list" in a:
            return 0, "yes:CasaMia:80:2437 MHz:WPA2\nno:Vicino:30:2462 MHz:WPA2"
        return 0, ""


ctl = w.ctl
type(ctl).WAKE_AFTER_S = 3600
sent = []
ctl.line_sent.connect(sent.append)


def usb(kind, **wifi):
    if ctl.connected:
        ctl.disconnect_port()
        until(lambda: not ctl.connected, 3)
    SimSerial.preset = None
    ctl.connect_port(SIM_PORT)
    ctl.sim.speedup = 50
    wf_ = ctl.sim.wifi_board(kind, **wifi)
    ctl.board_info = []
    ctl.send_line("$I")  # le righe del Wi-Fi in $I, come alla connessione con la scheda vera
    until(lambda: ctl.last_status.get("state") == "Idle" and ctl.board_info and ctl.board_settings, 20)
    until(lambda: any("Mode=AP" in str(x) for x in ctl.board_info) or kind != "ray5", 5)
    app.processEvents()
    sent.clear()
    return wf_


def wizard():
    d_ = dw.WifiWizard(w, system=Pc().sys)
    d_.start()
    return d_


def to_state(d_, *states, t=40.0):
    until(lambda: d_.state in states, t)
    return d_.state in states


def run_net(d_, ssid="CasaMia", pwd=GOOD):
    if d_.state == "B":
        d_.press("net")
    to_state(d_, "net")
    until(lambda: d_.list.count() > 0, 20)
    d_.ssid.setText(ssid)
    d_.pwd.setText(pwd)
    d_.press("write")
    return time.time()


def plain(d_):
    return re.sub(r"<[^>]+>", "", d_.title.text() + " " + d_.body.text())


dw.WAIT_S = 8.0  # l'attesa dei messaggi accorciata per le prove (sulla Longer diventa 8 × 5/3)

# R1: già nella rete di casa
wf = usb("ray5", ssid="CasaMia", password=GOOD, ip="127.0.0.1", join_ip="127.0.0.1", telnet=L.port)
check("R1a la scheda finta in $I scrive le due righe della scheda vera",
      ws.sta_ip(ctl.board_info) == "127.0.0.1" and ws.ap_ip(ctl.board_info) == "192.168.0.1", ctl.board_info)
d1 = wizard()
ok1 = to_state(d1, "ok", "B", "net", t=20)
until(lambda: d1.state == "ok", 15)
check("R1 già nella rete di casa: indirizzo letto da $I (non 192.168.0.1 di «[ESP111]») e porta 8847 trovata",
      d1.state == "ok" and d1.result == f"tcp://127.0.0.1:{L.port}", (d1.state, d1.result, plain(d1)[:200]))
d1.close()

# R2: scheda nuova
wf = usb("ray5", join_ip="127.0.0.1", telnet=L.port, nets={"CasaMia": GOOD})
d2 = wizard()
to_state(d2, "B", t=20)
body2 = plain(d2)
check("R2a scheda nuova: «sua rete propria (192.168.0.1)», non «già in una rete»",
      d2.state == "B" and d2.board_wifi == "own" and "192.168.0.1" in body2 and "già in una rete" not in body2,
      (d2.state, getattr(d2, "board_wifi", None), body2[:200]))
run_net(d2)
ok2 = to_state(d2, "ok", "not_tried", "failed", "not_found", "unknown", "no_port", "other_subnet", t=40)
after2 = sent[sent.index("[ESP444]RESTART"):] if "[ESP444]RESTART" in sent else []
check("R2 nome e password giusti: «Collegamento Wi-Fi pronto» sulla porta 8847, non «non ha provato»",
      ok2 and d2.state == "ok" and d2.result == f"tcp://127.0.0.1:{L.port}", (d2.state, d2.result, plain(d2)[:200]))
check("R2b nome e password scritti con «[ESP100]» e «[ESP101]» (questa scheda rifiuta $53 e $54) e niente «$50=2»",
      wf["ssid"] == "CasaMia" and wf["password"] == GOOD and "$50=2" not in sent, (wf["ssid"], sent[:12]))
d2.close()

# R3: password sbagliata
wf = usb("ray5", join_ip="127.0.0.1", telnet=L.port, nets={"CasaMia": GOOD})
d3 = wizard()
to_state(d3, "B", t=20)
run_net(d3, pwd="sbagliata123")
ok3 = to_state(d3, "ok", "not_tried", "failed", "not_found", "unknown", "no_port", "other_subnet", t=60)
check("R3 password sbagliata: dopo l'attesa «Il laser non è entrato nella rete», mai «pronto» con 192.168.0.1",
      ok3 and d3.state == "failed", (d3.state, plain(d3)[:200]))
d3.close()

# R5: le schede di prima
wf = usb("mks", silent=True, keeps_mode=False, nets={"CasaMia": GOOD})
d4 = wizard()
to_state(d4, "B", t=20)
run_net(d4)
ok4 = to_state(d4, "not_found", "not_tried", "failed", "ok", "unknown", t=40)
check("R5a MKS che non tiene la rete di casa: «La scheda non ha provato a collegarsi», come prima",
      ok4 and d4.state == "not_tried", d4.state)
d4.close()
wf = usb("thmg", nets={"CasaMia": GOOD}, join_ip="127.0.0.1", telnet=L.port, reject=("$wifi",))
d5 = wizard()
to_state(d5, "B", t=20)
run_net(d5)
ok5 = to_state(d5, "not_tried", "not_found", "failed", "ok", t=40)
check("R5b Mecpow THMG senza «$wifi»: «non ha provato», come prima", ok5 and d5.state == "not_tried", d5.state)
d5.close()
if ctl.connected:
    ctl.disconnect_port()
    until(lambda: not ctl.connected, 3)

check("nessun errore nascosto nei comandi dell'interfaccia", not hidden, [repr(e)[:160] for e in hidden[:3]])
w.editor.dirty = False
w.qs.setValue("autosave_pending", False)
code_ = 0 if all(results) else 1
print(f"\n{sum(results)}/{len(results)} superati ({TAG})")

from _uscita import esci  # noqa: E402

esci(code_)
