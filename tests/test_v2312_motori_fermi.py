# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — motori alimentati da fermi durante le calibrazioni (Jens, Ortur R2, 3-4/12/2026; M2 e M3).

Sull'Ortur R2 di Jens, mentre la testa aspetta ferma la foto, la scheda toglie corrente ai motori (impostazione $1,
«Step idle delay» di Grbl) e il tubo dell'aria sposta l'asse: i dischi dopo finiscono fuori posto. Ora, se la scheda
dichiara $1 sotto 255, le calibrazioni che parcheggiano e fotografano mostrano la casella «Tieni alimentati i motori
durante la calibrazione» (già spuntata): all'inizio $1=255, alla fine il valore di prima, SEMPRE.

A. il dato: lettura di $1, impronta della macchina, file su disco (anche rovinato);
B. la guardia sulla scheda simulata con $1 = 25, 0, 254, 255: valore di prima su disco prima di toccare la scheda,
   conferma con la rilettura, ripristino identico; scheda che rifiuta; macchina non ferma; allarme; cavo staccato;
   255 lasciato da una procedura finita male; valore cambiato dalla persona;
C. le copie delle impostazioni della scheda non salvano mai il 255 temporaneo;
D. nella finestra: la casella (quando si vede, spuntata alla nascita, riga di avviso senza spunta, scelta ricordata
   per macchina, testi che ci stanno in tutte le lingue) e il custode che rimette $1 dopo un programma chiuso a
   metà, mai su un'altra macchina, mai durante una procedura o un movimento, mai sopra un valore scelto dalla
   persona; scheda che rifiuta: avviso con il valore da rimettere a mano;
E. Taratura in un colpo: inizio e fine del giro; F. avviso alla lettura della scheda (M3) e messaggio del disco di
   controllo; T. traduzioni; X. guasti voluti.
La calibrazione vera con i motori che mollano sta in test_v2312_motori_calibrazione.py.
Uso: python tests/test_v2312_motori_fermi.py [classica|banco]
"""
import json
import os
import sys
import tempfile
import threading
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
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


from PySide6.QtGui import QFontMetrics  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget  # noqa: E402

app = QApplication([])
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)

from freelasercut import board_backup, machines  # noqa: E402
from freelasercut import camera as CAM  # noqa: E402
from freelasercut import motori_fermi as MF  # noqa: E402
from freelasercut.grbl import K40_PORT, SIM_PORT, GrblController  # noqa: E402
from freelasercut.ui import main_window as mw  # noqa: E402
from freelasercut.ui import motori_ui as MU  # noqa: E402

MF.ATTESA_FERMA, MF.ATTESA_LETTURA = 1.5, 3.0  # le attese vere sono 12 e 6 s: qui la scheda finta risponde subito


def spin(s):
    end = time.time() + s
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def until(fn, t=10.0):
    end = time.time() + t
    while time.time() < end and not fn():
        app.processEvents()
        time.sleep(0.005)
    return fn()


def nel_filo(fn, t=20.0):
    """Come fanno le procedure: la guardia lavora in un filo suo mentre la finestra gira."""
    out = {}
    threading.Thread(target=lambda: out.update(r=fn()), daemon=True).start()
    until(lambda: "r" in out, t)
    return out.get("r", "non è tornata")


def file_voci():
    try:
        with open(MF.percorso(), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


# ------------------------------------------------------------------ A: il dato
print("A. Il dato")
V = MF.valore
check("A1 $1 letto come intero: \"25\", \"25.000\", 0, \"254\", \"255\", chiave come testo",
      [V({1: "25"}), V({1: "25.000"}), V({1: 0}), V({1: "254"}), V({1: "255"}), V({"1": "30"})] == [25, 25, 0, 254, 255, 30])
check("A2 valori che non si capiscono: niente (testo, vuoto, 256, −1, 25,5, non un numero, niente $1, non un elenco)",
      [V({1: "abc"}), V({1: ""}), V({1: "256"}), V({1: "-1"}), V({1: "25.5"}), V({1: "nan"}), V({2: "0"}), V(None)]
      == [None] * 8)


class Finta:
    connected, port, busy, job_active, checking = True, "COM7", False, False, False

    def __init__(self, s1="25", info=None, area="400.000"):
        self.board_settings = {1: s1, 100: "80.000", 101: "80.000", 130: area, 131: "410.000"}
        self.board_info = info if info is not None else ["[VER:1.1h.20220925:]", "[OPT:VL,15,128]"]
        self.last_status = {"state": "Idle"}


check("A3 serve solo con $1 sotto 255: 25 sì, 0 sì, 254 sì, 255 no",
      [MF.serve(Finta(s)) for s in ("25", "0", "254", "255")] == [True, True, True, False])
k40, staccata, muta = Finta(), Finta(), Finta()
k40.port, staccata.connected = K40_PORT, False
muta.board_settings = {}
check("A4 K40, macchina non collegata, scheda che non dichiara $1: niente da fare",
      [MF.serve(k40), MF.serve(staccata), MF.serve(muta)] == [False, False, False])
a, b = Finta(), Finta(info=["[VER:1.1h.20220925:]", "[OPT:VL,15,128]", "[MSG:Mode=STA:SSID=casa:IP=192.168.1.9]"])
check("A5 l'impronta della macchina non cambia con le righe che cambiano a ogni connessione (rete, messaggi) né con $1",
      MF.impronta(a) and MF.impronta(a) == MF.impronta(b) == MF.impronta(Finta("255")), (MF.impronta(a), MF.impronta(b)))
check("A6 cambia con un'altra scheda (area diversa, versione diversa); vuota finché la scheda non è letta",
      MF.impronta(Finta(area="300.000")) != MF.impronta(a) != MF.impronta(Finta(info=["[VER:1.1f:]"]))
      and MF.impronta(Finta(info=[])) == "" and MF.impronta(muta) == "")
os.makedirs(os.path.dirname(MF.percorso()), exist_ok=True)
for testo in ("{rotto", "[]", '"ciao"', ""):
    with open(MF.percorso(), "w", encoding="utf-8") as fh:
        fh.write(testo)
    MF.dimentica()
    if MF.in_sospeso() != {}:
        check("A7 file rovinato: nessuna voce", False, testo)
        break
else:
    check("A7 file rovinato o di un'altra forma: nessuna voce, nessun errore", True)
with open(MF.percorso(), "w", encoding="utf-8") as fh:
    json.dump({"aa": {"prima": 255}, "bb": {"prima": "25"}, "cc": {"prima": True}, "dd": {"prima": -3},
               "ee": {"prima": 25, "porta": "COM3"}, "": {"prima": 10}, "ff": 25}, fh)
MF.dimentica()
check("A8 voci che non si capiscono scartate (255, testo, vero/falso, negativo, senza nome): resta solo quella buona",
      MF.in_sospeso() == {"ee": {"prima": 25, "porta": "COM3", "quando": ""}}, MF.in_sospeso())
try:
    MF._segna("zz", 255)
    passa = True
except ValueError:
    passa = False
check("A9 255 non si può segnare come «valore di prima»", not passa and "zz" not in MF.in_sospeso())
os.remove(MF.percorso())
MF.dimentica()

# ------------------------------------------------------------------ B: la guardia sulla scheda simulata
print("B. La guardia sulla scheda simulata")
c = GrblController()
c.connect_port(SIM_PORT)
until(lambda: c.board_settings.get(130) is not None and c.board_info, 8)
sim = c.sim
CHI = MF.impronta(c)


def scheda(v):
    """Mette $1 sulla scheda finta e lo fa rileggere al programma."""
    sim.settings[1] = str(v)
    n = c.settings_reads
    c.request_settings()
    until(lambda: c.settings_reads > n, 5)
    sim.setting_writes.clear()


for prima in (25, 0, 254):
    scheda(prima)
    g = MF.Guardia(c)
    ok1 = g.prenota()
    su_disco = (file_voci() or {}).get(CHI, {}).get("prima")
    intatta = sim.settings[1] == str(prima) and not sim.setting_writes
    acc = nel_filo(g.accendi)
    acceso = sim.settings[1] == "255" and MF.valore(c.board_settings) == 255 and (file_voci() or {}).get(CHI)
    copia = MF.veri(c, c.board_settings).get(1)
    rip = nel_filo(g.ripristina)
    check(f"B $1={prima}: il valore di prima è su disco prima di toccare la scheda; poi 255 confermato dalla rilettura; "
          "alla fine la scheda ha di nuovo il valore di prima, identico, e la voce è tolta",
          ok1 and su_disco == prima and intatta and acc is True and acceso and copia == str(prima) and rip is True
          and sim.settings[1] == str(prima) and MF.valore(c.board_settings) == prima and file_voci() is None
          and [w[:2] for w in sim.setting_writes] == [(1, "255"), (1, str(prima))],
          (ok1, su_disco, intatta, acc, acceso, copia, rip, sim.settings[1], sim.setting_writes))
    check(f"B $1={prima}: ripristina() una seconda volta non scrive più niente", nel_filo(g.ripristina) is True
          and len(sim.setting_writes) == 2)
scheda(255)
g = MF.Guardia(c)
check("B4 $1=255 (scelta della persona): niente da fare, niente su disco, nessuna scrittura",
      g.prenota() is False and nel_filo(g.accendi) is False and nel_filo(g.ripristina) is True and file_voci() is None
      and not sim.setting_writes)
scheda(25)
sim.refuse_settings = {1}
g = MF.Guardia(c)
g.prenota()
acc = nel_filo(g.accendi)
check("B5 scheda che rifiuta la scrittura: la procedura va avanti senza e lo dice; la scheda è com'era, la voce tolta",
      acc is False and "non ha accettato" in g.avviso and sim.settings[1] == "25" and file_voci() is None
      and nel_filo(g.ripristina) is True and len(sim.setting_writes) == 1, (acc, g.avviso, sim.setting_writes))
sim.refuse_settings = set()
scheda(25)
sim.state = "Alarm"
until(lambda: c.last_status.get("state") == "Alarm", 3)
g = MF.Guardia(c)
g.prenota()
acc = nel_filo(g.accendi)
check("B6 macchina in allarme all'inizio: non si scrive niente, si va avanti senza e lo si dice",
      acc is False and "non era ferma" in g.avviso and not sim.setting_writes and file_voci() is None, (acc, g.avviso))
sim.state = "Idle"
until(lambda: c.last_status.get("state") == "Idle", 3)
g = MF.Guardia(c)
g.prenota()
nel_filo(g.accendi)
sim.state = "Alarm"
until(lambda: c.last_status.get("state") == "Alarm", 3)
rip = nel_filo(g.ripristina)
check("B7 allarme durante la procedura: il valore di prima si rimette lo stesso (Grbl salva le impostazioni anche in "
      "allarme)", rip is True and sim.settings[1] == "25" and file_voci() is None, (rip, sim.settings[1]))
sim.state = "Idle"
until(lambda: c.last_status.get("state") == "Idle", 3)
g = MF.Guardia(c)
g.prenota()
nel_filo(g.accendi)
sim.refuse_settings = {1}
rip = nel_filo(g.ripristina)
check("B8 la scheda non accetta il ripristino: ripristina() dice di no, l'avviso ha il valore da rimettere a mano e la "
      "voce resta su disco", rip is False and "$1=25" in g.avviso and (file_voci() or {}).get(CHI, {}).get("prima") == 25
      and sim.settings[1] == "255", (rip, g.avviso, file_voci()))
sim.refuse_settings = set()
scheda(255)
g2 = MF.Guardia(c)
ok2 = g2.prenota()
check("B9 scheda rimasta a 255 da una procedura finita male: la procedura dopo la prende in carico con il valore VERO "
      "di prima (25, non 255) e non riscrive 255", ok2 and g2.prima == 25 and g2.accesa and nel_filo(g2.accendi) is True
      and not sim.setting_writes and file_voci()[CHI]["prima"] == 25, (ok2, g2.prima, sim.setting_writes))
check("B10 …e alla fine rimette 25", nel_filo(g2.ripristina) is True and sim.settings[1] == "25" and file_voci() is None)
MF._segna(CHI, 25)
scheda(30)
g = MF.Guardia(c)
g.prenota()
check("B11 voce vecchia (25) ma la persona nel frattempo ha messo 30: il valore di prima è 30",
      g.prima == 30 and file_voci()[CHI]["prima"] == 30)
nel_filo(g.accendi)
t0 = time.time()
c.disconnect_port()
spin(0.3)
rip = nel_filo(g.ripristina)
check("B12 cavo staccato durante la procedura: ripristina() torna subito (meno di 2 s) senza riuscirci, la voce resta",
      rip is False and time.time() - t0 < 3.0 and (file_voci() or {}).get(CHI, {}).get("prima") == 30,
      (rip, time.time() - t0, file_voci()))
os.remove(MF.percorso())
MF.dimentica()

# ------------------------------------------------------------------ C: copie delle impostazioni della scheda
print("C. Copie delle impostazioni della scheda")
f = Finta("255")
check("C1 senza voce in sospeso 255 è il valore della persona: resta 255", MF.veri(f, f.board_settings)[1] == "255")
MF._segna(MF.impronta(f), 25)
v = MF.veri(f, f.board_settings)
check("C2 con la voce in sospeso la copia ha il valore di prima (25) e il resto identico; l'originale non è toccato",
      v[1] == "25" and {k: x for k, x in v.items() if k != 1} == {k: x for k, x in f.board_settings.items() if k != 1}
      and f.board_settings[1] == "255")
altra = Finta("255", area="300.000")
check("C3 un'altra macchina a 255 non prende il valore di questa", MF.veri(altra, altra.board_settings)[1] == "255")
sorgente = open(os.path.join(ROOT, "freelasercut", "grbl.py"), encoding="utf-8").read()
check("C4 le due copie automatiche (alla connessione e prima di una modifica) passano da motori_fermi.veri",
      sorgente.count("board_backup.save(motori_fermi.veri(self, self.board_settings)") == 2
      and sorgente.count("board_backup.save(") == 2)
c2 = GrblController()
c2.connect_port(SIM_PORT)
until(lambda: c2.board_settings.get(130) is not None and c2.board_info, 8)
c2.sim.settings[1] = "255"
MF._segna(MF.impronta(c2), 25)
c2.port = "COM9"  # il simulatore non fa copie: per la prova si presenta come una porta vera
c2._backup_done = False
c2.auto_backup = True
n = c2.settings_reads
c2.request_settings()
until(lambda: c2.settings_reads > n, 5)
spin(0.2)
copie = board_backup.list_backups()
testo = open(copie[0][0] if isinstance(copie[0], (tuple, list)) else copie[0], encoding="utf-8").read() if copie else ""
check("C5 una lettura fatta mentre $1 è al 255 temporaneo: la copia salvata dice $1=25",
      copie and "$1=25" in testo and "$1=255" not in testo, testo[:200])
c2.port = SIM_PORT
c2.disconnect_port()
spin(0.3)
os.remove(MF.percorso())
MF.dimentica()

# ------------------------------------------------------------------ D: nella finestra
print("D. La casella e il custode")
w = mw.MainWindow()
mw.apply_look(app) if hasattr(mw, "apply_look") else None
w.show()
app.processEvents()
check("D0 la finestra ha il custode, che guarda ogni 3 s", isinstance(w.motori, MU.Custode) and w.motori.timer.isActive()
      and w.motori.timer.interval() == 3000)
w.motori.timer.setInterval(150)
ospite = QWidget()  # nel programma la casella sta sempre dentro un pannello o una finestra
box = MU.CasellaMotori(w, ospite)
check("D1 macchina non collegata: la casella non si vede e non vale", box.isHidden() and not box.attiva())
i = w.port_combo.findData(SIM_PORT)
w.port_combo.setCurrentIndex(i)
w.toggle_connection()
until(lambda: w.ctl.connected and w.ctl.board_settings.get(130) is not None and w.ctl.board_info, 10)
spin(0.3)
ctl, sim = w.ctl, w.ctl.sim
CHI = MF.impronta(ctl)


def scheda_w(v):
    sim.settings[1] = str(v)
    n = ctl.settings_reads
    ctl.request_settings()
    until(lambda: ctl.settings_reads > n, 5)
    spin(0.05)


check("D2 collegata a una scheda con $1=25: la casella compare da sola, già spuntata, con la spiegazione e senza la "
      "riga di avviso", not box.isHidden() and box.box.isChecked() and not box.perche.isHidden()
      and box.avviso.isHidden() and box.attiva())
check("D3 il suggerimento dice il valore di adesso e che alla fine torna", "adesso 25" in box.box.toolTip()
      and "torna 25" in box.box.toolTip(), box.box.toolTip())
box.box.setChecked(False)
check("D4 tolta la spunta: compare la riga di avviso (nessuna finestra da chiudere) e la casella non vale più",
      not box.avviso.isHidden() and "tienila d'occhio" in box.avviso.text() and not box.attiva()
      and QApplication.activeModalWidget() is None)
box2 = MU.CasellaMotori(w, ospite)
check("D5 la scelta si ricorda per questa macchina: una casella nuova nasce senza spunta, con la riga di avviso",
      not box2.box.isChecked() and not box2.avviso.isHidden())
vero_nome = w.profile.name
w.profile.name = "Un'altra macchina"
box3 = MU.CasellaMotori(w, ospite)
w.profile.name = vero_nome
check("D6 …ma per un'altra macchina nasce spuntata", box3.box.isChecked())
box.box.setChecked(True)
check("D7 rimessa la spunta: la riga di avviso sparisce e la scelta è ricordata", box.avviso.isHidden() and box.attiva()
      and MU.scelta(w.qs, vero_nome) is True)
w.qs.setValue(MU.CHIAVE_SCELTA, "{rotto")
check("D8 scelta salvata rovinata: vale la partenza (spuntata), nessun errore", MU.scelta(w.qs, vero_nome) is True)
w.qs.setValue(MU.CHIAVE_SCELTA, ["a", "b"])
check("D9 …anche se al posto del testo c'è un elenco", MU.scelta(w.qs, vero_nome) is True)
scheda_w(255)
check("D10 scheda con $1=255: la casella sparisce da sola e non vale", box.isHidden() and not box.attiva())
scheda_w(25)
check("D11 tornata a 25: ricompare", not box.isHidden() and box.attiva())
pannello = w.camera_panel if hasattr(w, "camera_panel") else None
casella_pannello = next((x for x in w.findChildren(MU.CasellaMotori) if x not in (box, box2, box3)), None)
check("D12 il pannello della telecamera ha la sua casella", casella_pannello is not None)
# i testi nelle sei lingue: la casella (una riga sola) deve stare in 330 px con il carattere vero
fm = QFontMetrics(box.box.font())
larghi = []
for lingua in ("it", "en", "es", "fr", "pt", "de"):
    t = box.box.text()
    if lingua != "it":
        cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lingua + ".json"), encoding="utf-8"))
        t = cat.get(t, "")
    larghi.append((lingua, fm.horizontalAdvance(t) + 28 if t else 9999))
check("D13 il testo della casella sta in una riga di 330 px in tutte e sei le lingue (carattere vero)",
      all(n <= 330 for _l, n in larghi), larghi)
check("D14 spiegazione e avviso vanno a capo da soli", box.perche.wordWrap() and box.avviso.wordWrap())

print("   il custode")
cu = w.motori


def scritture():
    return [x[:2] for x in sim.setting_writes]


# programma chiuso a metà: su disco la voce, sulla scheda il 255
sim.setting_writes.clear()
MF._segna(CHI, 25, "SIMULATORE")
MF.dimentica()  # come un programma appena riaperto: la voce si legge dal file
scheda_w(255)
ok = until(lambda: sim.settings[1] == "25" and file_voci() is None, 6)
check("D15 programma chiuso a metà di una calibrazione: alla prima lettura della stessa macchina $1 torna 25, la voce "
      "si toglie solo dopo la conferma e la barra di stato lo dice", ok and scritture() == [(1, "25")]
      and cu.rimessi == 1 and "$1=25" in w.statusBar().currentMessage(), (scritture(), w.statusBar().currentMessage()))
# un'altra macchina
sim.setting_writes.clear()
MF._segna("un'altra-macchina", 25)
scheda_w(255)
spin(0.8)
check("D16 la voce in sospeso è di un'altra macchina: su questa non si scrive niente e la voce resta",
      not scritture() and sim.settings[1] == "255" and "un'altra-macchina" in (file_voci() or {}), (scritture(), file_voci()))
MF._togli("un'altra-macchina")
# la persona ha scelto un altro valore
MF._segna(CHI, 25)
scheda_w(40)
spin(0.6)
check("D17 voce in sospeso (25) ma sulla scheda c'è 40, messo dalla persona: resta 40, nessuna scrittura, voce tolta",
      not scritture() and sim.settings[1] == "40" and file_voci() is None, (scritture(), file_voci()))
# durante una procedura
MF.occupa()
MF._segna(CHI, 25)
scheda_w(255)
spin(0.9)
ferma_ok = not scritture() and sim.settings[1] == "255"
MF.libera()
ok = until(lambda: sim.settings[1] == "25" and file_voci() is None, 6)
check("D18 finché una procedura è al lavoro il custode non tocca la scheda; appena finisce rimette 25",
      ferma_ok and ok and scritture() == [(1, "25")], (ferma_ok, ok, scritture()))
# durante un movimento (la scheda finta, come quella vera, non esegue «$» mentre si muove: si guarda quando il
# programma PROVA a scrivere)
prove_di_scrittura = []
vera_ws = ctl.write_setting


def ws_spia(n, v):
    prove_di_scrittura.append((n, v, ctl.last_status.get("state")))
    vera_ws(n, v)


vera_rs = ctl.request_settings


def rs_spia():
    prove_di_scrittura.append(("$$", None, ctl.last_status.get("state")))
    vera_rs()


ctl.write_setting, ctl.request_settings = ws_spia, rs_spia
sim.setting_writes.clear()
sim.speedup = 1
ctl.send_line("G90")
ctl.send_line("G1 X60 F600")
until(lambda: ctl.last_status.get("state") == "Run", 3)
MF._segna(CHI, 25)
sim.settings[1] = "255"
ctl.board_settings[1] = "255"
spin(0.7)
in_corsa = ctl.last_status.get("state") == "Run" and not prove_di_scrittura
ok = until(lambda: sim.settings[1] == "25" and file_voci() is None, 15)
check("D19 testa in movimento: il programma non scrive e non chiede niente alla scheda; a macchina ferma $1 torna 25",
      in_corsa and ok and (1, 25, "Idle") in prove_di_scrittura and all(x[2] == "Idle" for x in prove_di_scrittura),
      (in_corsa, ok, prove_di_scrittura))
sim.speedup = 60
# scheda che rifiuta
sim.setting_writes.clear()
sim.refuse_settings = {1}
MF._segna(CHI, 25)
scheda_w(255)
until(lambda: w.banner.isVisible(), 8)
spin(1.0)
check("D20 la scheda rifiuta il ripristino: dopo quattro tentativi un avviso con il valore da rimettere a mano, poi "
      "basta scritture; la voce resta per la prossima connessione",
      w.banner.isVisible() and "$1=25" in w.banner_text.text() and len(scritture()) == MU.TENTATIVI
      and file_voci()[CHI]["prima"] == 25, (w.banner_text.text()[:120], len(scritture())))
w.banner.hide()
sim.refuse_settings = set()
sim.setting_writes.clear()
scheda_w(255)
spin(0.6)
fermo = not scritture() and sim.settings[1] == "255"
ctl.connection_changed.emit(True, "")  # come alla connessione dopo: si riparte
ok = until(lambda: sim.settings[1] == "25" and file_voci() is None, 6)
check("D21 dopo l'avviso non insiste (nessun'altra scrittura); alla connessione dopo, con la scheda che accetta, "
      "$1 torna 25", fermo and ok and scritture() == [(1, "25")], (fermo, ok, scritture()))
sim.setting_writes.clear()
n_letture = ctl.settings_reads
spin(0.6)
check("D22 senza voci in sospeso il custode non scrive e non chiede niente alla scheda", not scritture()
      and ctl.settings_reads == n_letture)
# la lettura in memoria è vecchia: la scheda ha 255 ma il programma ricorda ancora 25 (scrittura senza rilettura)
MF.occupa()
MF._segna(CHI, 25)
sim.settings[1] = "255"
ctl.board_settings[1] = "25"
sim.setting_writes.clear()
MF.libera()
ok = until(lambda: sim.settings[1] == "25" and file_voci() is None, 6)
check("D23 lettura in memoria vecchia (dice 25, la scheda ha 255): il custode rilegge prima di decidere e rimette 25 "
      "(senza rileggere avrebbe tolto la voce lasciando 255)", ok and scritture() == [(1, "25")], (ok, scritture(), file_voci()))

# ------------------------------------------------------------------ E: Taratura in un colpo
print("E. Taratura in un colpo")
from freelasercut.ui.dialogs_taratura import TaraturaDialog  # noqa: E402

dlg = TaraturaDialog(w)
dlg.show()
app.processEvents()
check("E1 la finestra ha la casella, spuntata", isinstance(dlg.motori, MU.CasellaMotori) and dlg.motori.attiva())
chiamate = []
sim.setting_writes.clear()
dlg._motori_via(lambda: chiamate.append((sim.settings[1], MF.occupate())))
until(lambda: chiamate, 6)
check("E2 all'inizio del giro: $1=255 confermato PRIMA che la testa parta, valore di prima su disco, custode fermo",
      chiamate == [("255", 1)] and scritture() == [(1, "255")] and file_voci()[CHI]["prima"] == 25, (chiamate, scritture()))
spin(0.6)
check("E3 durante il giro nessuno rimette $1", sim.settings[1] == "255" and scritture() == [(1, "255")])
dlg._motori_fine()
ok = until(lambda: sim.settings[1] == "25" and file_voci() is None, 6)
check("E4 a giro finito la scheda torna a 25 e la voce si toglie", ok and scritture() == [(1, "255"), (1, "25")]
      and MF.occupate() == 0, (scritture(), MF.occupate()))
dlg._motori_fine()
spin(0.4)
check("E5 la fine chiamata due volte non fa niente di più", scritture() == [(1, "255"), (1, "25")] and MF.occupate() == 0)
dlg.motori.box.setChecked(False)
chiamate.clear()
sim.setting_writes.clear()
dlg._motori_via(lambda: chiamate.append(sim.settings[1]))
spin(0.4)
check("E6 senza spunta: il giro parte subito e sulla scheda non si scrive niente",
      chiamate == ["25"] and not scritture() and file_voci() is None and MF.occupate() == 0, (chiamate, scritture()))
dlg.motori.box.setChecked(True)
chiamate.clear()
dlg._motori_via(lambda: chiamate.append(1))
until(lambda: chiamate, 6)
dlg.close()
ok = until(lambda: sim.settings[1] == "25" and file_voci() is None, 6)
check("E7 finestra chiusa a metà di un giro: la scheda torna a 25", ok and MF.occupate() == 0, (sim.settings[1], MF.occupate()))
sim.refuse_settings = {1}
dlg = TaraturaDialog(w)
chiamate.clear()
sim.setting_writes.clear()
dlg._motori_via(lambda: chiamate.append(sim.settings[1]))
until(lambda: chiamate, 8)
check("E8 scheda che rifiuta: il giro parte lo stesso, senza, e la barra di stato lo dice",
      chiamate == ["25"] and "non ha accettato" in w.statusBar().currentMessage(), (chiamate, w.statusBar().currentMessage()))
dlg._motori_fine()
sim.refuse_settings = set()
until(lambda: file_voci() is None, 6)
check("E9 …e non resta nessuna voce in sospeso", file_voci() is None and sim.settings[1] == "25", file_voci())
sorg = open(os.path.join(ROOT, "freelasercut", "ui", "dialogs_taratura.py"), encoding="utf-8").read()
check("E10 la fine del giro è chiamata in tutte le uscite (foto non riuscita, avvio annullato, giro fermato, foto di "
      "dopo, finestra chiusa)", sorg.count("self._motori_fine()") >= 6, sorg.count("self._motori_fine()"))

# la finestrella della calibrazione della camera della testa
from freelasercut import head_camera_ui as HU  # noqa: E402

carta = getattr(getattr(w, "camera", None), "head", None)  # la scheda della camera della testa (pannello telecamera)
hd = HU.HeadCalDialog(carta, 20) if carta is not None else None
app.processEvents()
check("E11 la finestrella della calibrazione della camera della testa ha la casella, spuntata e valida",
      hd is not None and isinstance(hd.motori, MU.CasellaMotori) and not hd.motori.isHidden() and hd.motori.attiva())
sorg = open(os.path.join(ROOT, "freelasercut", "head_camera_ui.py"), encoding="utf-8").read()
check("E12 la scelta arriva alla procedura solo dalla finestrella (senza finestrella, di serie, no)",
      "keep_motors = dlg.motori.attiva()" in sorg and "self.cal.keep_motors = bool(keep_motors)" in sorg
      and "cal_thickness=None, keep_motors=False)" in sorg)
sorg = open(os.path.join(ROOT, "freelasercut", "camera_panel.py"), encoding="utf-8").read()
check("E13 nel pannello della telecamera la scelta arriva alla calibrazione a dischi, non alla sola foto dei dischi",
      'self.autocam.keep_motors = method != "photo" and self.motori.attiva()' in sorg)
if hd is not None:
    hd.close()

# ------------------------------------------------------------------ F: avviso alla lettura (M3) e disco di controllo
print("F. Avvisi")
SET = {"130": "400.000", "131": "400.000", "32": "1", "30": "1000"}
note = lambda s: " | ".join(t for _k, t in machines.identify(["Grbl 1.1h ['$' for help]"], [], s).notes)  # noqa: E731
n25, n255, nsenza = note(dict(SET, **{"1": "25"})), note(dict(SET, **{"1": "255"})), note(SET)
check("F1 «Riconosci la macchina» con $1=25: una riga informativa che nomina la casella",
      "$1 = 25" in n25 and "Tieni alimentati i motori durante la calibrazione" in n25, n25)
check("F2 con $1=255 o senza $1 la riga non c'è", "alimentati" not in n255 and "alimentati" not in nsenza)
tipo = [k for k, t in machines.identify(["Grbl 1.1h"], [], dict(SET, **{"1": "25"})).notes if "alimentati" in t]
check("F3 è un'informazione, non un avviso né un errore", tipo == ["info"], tipo)
m1 = CAM.causa_motori(Finta("25"))
check("F4 il messaggio del disco di controllo rimanda alla casella (non più alla console)",
      "Tieni alimentati i motori durante la calibrazione" in m1 and "console" not in m1 and "adesso 25" in m1, m1)
check("F5 con $1=255 (anche messo dalla casella) quella causa non viene nominata", CAM.causa_motori(Finta("255")) == "")

# ------------------------------------------------------------------ T: traduzioni
print("T. Traduzioni")
CHIAVI = [box.box.text(), box.perche.text(),
          "Senza questa opzione, da ferma la testa potrebbe spostarsi: tienila d'occhio durante la calibrazione.",
          "Scheda rimessa com'era prima della calibrazione: $1={0} (i motori da fermi si spengono di nuovo).",
          MF.da_rimettere_a_mano("{0}"),
          "La scheda non ha accettato di tenere alimentati i motori ($1=255): la procedura va avanti senza. Tieni "
          "d'occhio la testa.",
          "Non ho potuto tenere alimentati i motori (la macchina non era ferma): la procedura va avanti senza. Tieni "
          "d'occhio la testa."]
mancano = []
for lingua in ("en", "es", "fr", "pt", "de"):
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lingua + ".json"), encoding="utf-8"))
    for k in CHIAVI:
        if not cat.get(k) or cat[k] == k:
            mancano.append((lingua, k[:40]))
check("T1 i sette testi nuovi sono tradotti nelle cinque lingue", not mancano, mancano[:6])
cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", "de.json"), encoding="utf-8"))
check("T2 nelle traduzioni $1, {0} e 255 restano come sono", all(
    ("$1" in cat.get(k, "")) == ("$1" in k) and ("{0}" in cat.get(k, "")) == ("{0}" in k) for k in CHIAVI))

# ------------------------------------------------------------------ X: guasti voluti
print("X. Guasti voluti")
vera = MF.veri
MF.veri = lambda ctl_, s: s
f = Finta("255")
MF._segna(MF.impronta(f), 25)
guasta = MF.veri(f, f.board_settings)[1]
MF.veri = vera
MF._togli(MF.impronta(f))
check("X1 guasto «la copia prende le impostazioni così come sono»: salverebbe 255 come valore della persona (C2 lo vede)",
      guasta == "255")
vera = MU.CasellaMotori.attiva
MU.CasellaMotori.attiva = lambda self: True
dlg = TaraturaDialog(w)
dlg.motori.box.setChecked(False)
sim.setting_writes.clear()
chiamate.clear()
dlg._motori_via(lambda: chiamate.append(1))
until(lambda: chiamate, 6)
MU.CasellaMotori.attiva = vera
guasto = scritture()
dlg._motori_fine()
until(lambda: sim.settings[1] == "25" and file_voci() is None, 6)
dlg.motori.box.setChecked(True)
check("X2 guasto «si scrive anche senza spunta»: $1=255 parte lo stesso (E6 lo vede)", guasto == [(1, "255")], guasto)
vera = MU.CasellaMotori.aggiorna
MU.CasellaMotori.aggiorna = lambda self, *a: None
bx = MU.CasellaMotori(w, ospite)
bx.avviso.setVisible(False)
bx.box.setChecked(False)
MU.CasellaMotori.aggiorna = vera
check("X3 guasto «l'avviso non compare»: senza spunta la riga resta nascosta (D4 lo vede)", bx.avviso.isHidden())
bx.box.setChecked(True)
vero = MF.che_fare
MF.che_fare = lambda ctl_: ("rimetti", 25) if MF.in_sospeso() else (None, None)  # non guarda di chi è la voce
sim.setting_writes.clear()
MF._segna("un'altra-macchina", 25)
scheda_w(255)
until(lambda: scritture(), 3)
MF.che_fare = vero
guasto = scritture()
MF._togli("un'altra-macchina")
scheda_w(25)
check("X4 guasto «il custode non guarda di chi è la voce»: scrive su una macchina che non è la sua (D16 lo vede)",
      (1, "25") in guasto, guasto)
vero_g = MU.Custode.guarda
MU.Custode.guarda = lambda self: self._letto()  # decide sulla lettura in memoria, senza rileggere la scheda
MF.occupa()
MF._segna(CHI, 25)
sim.settings[1] = "255"
ctl.board_settings[1] = "25"
sim.setting_writes.clear()
MF.libera()
until(lambda: file_voci() is None, 3)
guasto = (sim.settings[1], file_voci())
MU.Custode.guarda = vero_g
scheda_w(25)
check("X4b guasto «il custode non rilegge»: toglie la voce e la scheda resta a 255 (D23 lo vede)",
      guasto == ("255", None), guasto)
vero = MF._ferma
MF._ferma = lambda ctl_, stati: True  # non guarda se la macchina è ferma
sim.setting_writes.clear()
sim.speedup = 1
prove_di_scrittura.clear()
ctl.send_line("G1 X5 F600")
until(lambda: ctl.last_status.get("state") == "Run", 3)
MF._segna(CHI, 25)
sim.settings[1] = "255"
ctl.board_settings[1] = "255"
until(lambda: prove_di_scrittura, 2)
in_corsa = bool(prove_di_scrittura) and prove_di_scrittura[0][2] == "Run"
MF._ferma = vero
until(lambda: sim.settings[1] == "25" and file_voci() is None, 15)
sim.speedup = 60
check("X5 guasto «il custode non aspetta la macchina ferma»: parla con la scheda con la testa in movimento (D19 lo "
      "vede)", in_corsa, prove_di_scrittura)
ctl.write_setting, ctl.request_settings = vera_ws, vera_rs

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
w.toggle_connection()
spin(0.3)
w.close()
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
