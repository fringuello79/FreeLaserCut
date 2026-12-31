# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Verso la 1.0: sicurezza e responsabilità.

(A) avvertenze: testo unico, due conferme, file dell'accettazione, rifiuto, testo cambiato; (B) occhiali e raggio
invisibile per ogni modello del catalogo; (C) Puntino, Lucciola e filo di laser spenti con infrarosso e CO2; (D) avviso
della potenza costante; (E) ritorni lenti nelle pause e a fine lavoro; (F) Release solo con le prove verdi; (G) sito,
README, installatore; (H) guasti voluti.
Uso: python tests/test_v252_verso_1_0.py [classica|banco]
"""
import json
import os
import re
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


def leggi(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as fh:
        return fh.read()


from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QTransform  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMessageBox  # noqa: E402

app = QApplication([])
finestre = []
QMessageBox.exec = lambda self: (finestre.append(self.text()), 0)[1]
QMessageBox.clickedButton = lambda self: None  # si annulla sempre
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Yes))

from freelasercut import avvertenze as A  # noqa: E402
from freelasercut import i18n, machines, occhiali  # noqa: E402
from freelasercut.core import gcode  # noqa: E402
from freelasercut.core.document import Document, RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.lucio import motore  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402
from freelasercut.ui import dialogs_avvertenze as DA  # noqa: E402
from freelasercut.ui import main_window, panels_machine  # noqa: E402


def spin(s):
    t = time.time()
    while time.time() - t < s:
        app.processEvents()
        time.sleep(0.005)


def aspetta(cond, s=15):
    t = time.time()
    while not cond() and time.time() - t < s:
        spin(0.02)
    return cond()


# ================================================================ A  avvertenze
cart = tempfile.mkdtemp()
f = os.path.join(cart, A.FILE)
check("A1 otto punti, e le frasi approvate sullo Stop e sugli occhiali senza un numero fisso", len(A.punti()) == 8
      and A.punti()[1].endswith("Il comando Stop del programma non sostituisce il pulsante di emergenza della macchina.")
      and "adatti alla lunghezza d'onda del laser" in A.punti()[2] and "450" not in A.testo())
testi = {}
for lang in i18n.LANGUAGES:
    testi[lang] = A.testo(lang)
check("A2 il testo è tradotto davvero in tutte le lingue, con otto punti e la GPL",
      len(set(testi.values())) == len(i18n.LANGUAGES)
      and all(re.findall(r"^(\d)\. ", t, re.M) == list("12345678") and "GNU GPL 3.0" in t for t in testi.values()))
check("A2b chiedere il testo in un'altra lingua non cambia la lingua in uso", i18n.language() == "it")
art = []
for lang in i18n.LANGUAGES:
    i18n.set_language(lang)
    c = A.casella_2()
    art.append(all(x in c for x in ("1341", "1342", "3 (", "4 (", "5 (", "8 (")))
i18n.set_language("it")
check("A3 la seconda casella cita gli articoli e i punti 3, 4, 5 e 8 in tutte le lingue", all(art), art)
check("A4 mai accettate: si chiedono", A.da_chiedere(cart) and A.accettazione(cart) is None)
check("A5 accettate: non si chiedono più, con versione, data e lingua", A.accetta(cart) and not A.da_chiedere(cart)
      and A.accettazione(cart)["versione"] == A.VERSIONE and A.accettazione(cart)["lingua"] == "it")
A.VERSIONE += 1
check("A6 se il testo cambia si chiedono di nuovo", A.da_chiedere(cart))
A.VERSIONE -= 1
rotti = []
for r in ("", "{", "[]", "3", '{"versione": "1"}', '{"versione": true}', '{"versione": 0}', '{"versione": null}'):
    with open(f, "w", encoding="utf-8") as fh:
        fh.write(r)
    rotti.append(A.da_chiedere(cart))
check("A7 un file rovinato vale come mai accettate (8 casi), senza errori", all(rotti), rotti)
check("A8 cartella che non si può scrivere: nessun errore, si richiederà", A.accetta(os.path.join(f, "x")) is False)

d = DA.AvvertenzeDialog()
stati = []
for a, b in ((0, 0), (1, 0), (0, 1), (1, 1)):
    d.uno.box.setChecked(bool(a))
    d.due.box.setChecked(bool(b))
    d.setResult(0)
    d.accept()
    stati.append((d.ok.isEnabled(), d.result() == QDialog.Accepted))
check("A9 «Accetto» solo con tutte e due le caselle, anche chiamato da codice o con Invio",
      stati == [(False, False)] * 3 + [(True, True)], stati)
d = DA.AvvertenzeDialog()
d.show()
QTest.keyClick(d, Qt.Key_Return)
check("A10 Invio appena aperta non accetta; il clic sul testo spunta la casella", d.result() != QDialog.Accepted
      and (QTest.mouseClick(d.uno.label, Qt.LeftButton), d.uno.box.isChecked())[1] and not d.ok.isEnabled())
check("A11 nella finestra c'è tutto il testo", all(p in d.testo.toPlainText() for p in A.punti()))
d.reject()
d = DA.AvvertenzeDialog(chiedi=False)
check("A12 da Aiuto si legge soltanto: nessuna casella e nessun «Accetto»", d.uno is None and d.ok is None)
vero = os.path.join(TMP, "FreeLaserCut", A.FILE)
check("A13 rifiuto: non si va avanti e non resta scritto niente",
      DA.chiedi(lambda _d: QDialog.Rejected) is False and not os.path.exists(vero))
check("A14 nelle prove automatiche non compare mai", DA.serve() is False)
piat, nfr = QGuiApplication.platformName, os.environ.pop("FLC_NO_FIRST_RUN")
QGuiApplication.platformName = staticmethod(lambda: "windows")
prima = DA.serve()
ok = DA.chiedi(lambda _d: QDialog.Accepted)
check("A15 su un PC vero compare la prima volta, e dopo aver accettato mai più", prima and ok and not DA.serve()
      and os.path.exists(vero))
QGuiApplication.platformName = piat
os.environ["FLC_NO_FIRST_RUN"] = nfr
src = leggi("freelasercut", "ui", "main_window.py")
m = src[src.index("def main(app=None"):]
check("A16 si chiedono prima della scelta dell'interfaccia e della finestra principale, e il rifiuto chiude",
      m.index("dialogs_avvertenze.serve()") < m.index("needs_choice(") < m.index("build_main_window()")
      and re.search(r"if not dialogs_avvertenze\.chiedi\(run_startup_dialog\):.*?\n {12}return\n", m, re.S))

# ================================================================ B  occhiali
ATTESE = {"Acmer P3 2W IR": (1064,), "Acmer P3 2-in-1 (diodo + IR)": (450, 1064), "Atomstack Hurricane 55W CO2": (10600,),
          "Sculpfun E1 3W IR": (1064,), "Sculpfun iCube Ultra Dual 1.2W IR": (1064,), "OMTech K40+ 40W CO2": (10600,),
          "Ortur R2 Smart 10W / 1.3W IR": (450, 1064), "Longer Nano Duo (galvo)": (450, 1064)}
sbagliati = []
nomi = list(dict.fromkeys(list(machines.catalog_names()) + list(ATTESE)))
for n in nomi:
    p = machines.preset_profile(n)
    if p.model == "Laser GRBL":
        att = ()
    else:
        att = ATTESE.get(n, (450,))
    if occhiali.onde(p) != att:
        sbagliati.append((n, occhiali.onde(p), att))
check(f"B1 ogni modello del catalogo ({len(nomi)}) ha la sua lunghezza d'onda", not sbagliati, sbagliati[:6])
K40, B1 = MachineProfile.k40(), MachineProfile()
IR, CO2 = machines.preset_profile("Sculpfun E1 3W IR"), machines.preset_profile("Atomstack Hurricane 55W CO2")
DUE, GEN = machines.preset_profile("Ortur R2 Smart 10W / 1.3W IR"), machines.preset_profile("Laser GRBL")
check("B2 K40 = CO2 anche se nel profilo è rimasta la potenza del B1", occhiali.onde(K40) == (10600,)
      and K40.optical_power == B1.optical_power)
mio = MachineProfile(name="Mio", model="Una macchina mia")
check("B3 profilo sconosciuto con la potenza del B1 rimasta dentro: nessun numero inventato", occhiali.onde(mio) == ()
      and "nm" not in occhiali.per(mio))
check("B4 testi: 450, 1064, 10600, i due moduli, e senza numero", [occhiali.per(x) for x in (B1, IR, CO2)]
      == ["450 nm", "1064 nm", "10600 nm"] and occhiali.per(DUE).startswith("450 nm o 1064 nm")
      and occhiali.per(GEN) == "la lunghezza d'onda del tuo laser")
check("B5 invisibile solo con infrarosso e CO2; con due moduli o se non si sa niente si toglie",
      [occhiali.invisibile(x) for x in (B1, IR, CO2, K40, DUE, GEN, mio)] == [False, True, True, True, False, False, False])
# 1.0: anche il puntino della calibrazione dall'alto segue la stessa regola (prima accendeva il laser con qualunque
# macchina: con la K40 alla potenza della manopola, con l'infrarosso senza che nessuno lo vedesse)
from freelasercut import camera as CAM  # noqa: E402

MANOPOLA = MachineProfile(power_knob=True)  # potenza dalla manopola anche senza sapere che laser è
check("B5b il puntino della calibrazione non si usa con raggio invisibile o potenza dalla manopola; con il diodo blu, "
      "con due moduli o se non si sa resta com'era", [CAM.puntino_vietato(x) for x in (B1, IR, CO2, K40, DUE, GEN, mio, MANOPOLA)]
      == [False, True, True, True, False, False, False, True])


class _FintaCam:
    size = (640, 480)


def _prova_metodo(prof, metodo):
    """Fa partire la scelta del metodo senza macchina: -> (che cosa è stato chiamato, modello, messaggio, note)."""
    ac = CAM.AutoCam.__new__(CAM.AutoCam)
    ac.profile, ac.ctl, ac.cam, ac.method, ac.grid_n = prof, None, _FintaCam(), metodo, 5
    ac.target_grid, ac._spot_failed, ac.used_method = None, False, ""
    fatto, note = [], []
    ac._spot_method = lambda grid: fatto.append("puntino") or []
    ac._sequential_method = lambda: fatto.append("dischi") or []
    ac._note = note.append
    model, msg = ac._calibrate()
    return fatto, model, msg, note, ac._spot_failed


f, m, msg, note, fallito = _prova_metodo(K40, "auto")
check("B5c K40, metodo automatico: il puntino non parte, si passa ai dischi e il registro lo dice",
      f == ["dischi"] and not fallito and any("puntino saltato" in n for n in note), (f, note))
f, m, msg, note, fallito = _prova_metodo(IR, "spot")
check("B5d infrarosso, «solo puntino»: non parte niente e il messaggio dice perché e che cosa scegliere",
      f == [] and m is None and "raggio è invisibile" in msg and "bersaglio inciso" in msg, (f, msg))
f, m, msg, note, fallito = _prova_metodo(B1, "auto")
check("B5e diodo blu, automatico: come prima, prima il puntino e poi i dischi", f == ["puntino", "dischi"] and fallito, f)
_vero = CAM.puntino_vietato
CAM.puntino_vietato = lambda prof: False
f, m, msg, note, fallito = _prova_metodo(K40, "auto")
CAM.puntino_vietato = _vero
check("X0 guasto «il puntino parte con tutte le macchine»: se ne accorge B5c", f == ["puntino", "dischi"], f)
fissi = []
for base, _d, files in os.walk(os.path.join(ROOT, "freelasercut")):
    for x in files:
        if x.endswith(".py"):
            t = leggi(os.path.relpath(os.path.join(base, x), ROOT))
            fissi += [(x, r.strip()[:80]) for r in t.splitlines()
                      if re.search(r"(occhiali|lente)[^\n]{0,40}\b(450|445|50 mm)", r, re.I) and "1.0" not in r
                      and x != "occhiali.py"]
check("B6 nel programma nessuna frase con gli occhiali per 450 nm o la lente da 50 mm fissi", not fissi, fissi)

# ================================================================ C  finestra vera
from freelasercut.settings_store import app_settings  # noqa: E402

aperto = {}
for nome, p in (("ir", IR), ("k40", K40), ("blu", B1)):
    q = app_settings()
    q.setValue("profile_path", p.save())
    q.sync()
    w = main_window.MainWindow()
    aperto[nome] = (w.ctl.beam_invisible, bool(getattr(w.laser, "_power_knob", False)), w.laser.eyes_note.text(),
                    w.laser.glow_cap)
    if nome != "blu":
        w.close()
check("C0 appena aperto il programma, prima di collegare: raggio, manopola, occhiali e tetto della Lucciola sono già "
      "quelli della macchina", aperto["ir"][0] and "1064 nm" in aperto["ir"][2] and aperto["k40"][1]
      and not aperto["blu"][0] and "450 nm" in aperto["blu"][2] and aperto["blu"][3] < 1.0, aperto)
w.show()
w.ctl.connect_port(SIM_PORT)
aspetta(lambda: w.ctl.connected and w.ctl.last_status.get("state") == "Idle")
lp, sim = w.laser, w.ctl
mandate = []
vero_send = w.ctl.send_line
w.ctl.send_line = lambda line, *a, **k: (mandate.append(line), vero_send(line, *a, **k))[1]


def metti(p):
    w.on_profile(p)
    spin(0.05)


def accendi():
    """Prova tutte le strade che accendono il laser per far vedere un punto. -> righe con M3 mandate"""
    mandate.clear()
    lp._glow_warned = True
    lp.fire_changed(True)
    lp.fire_changed(False)
    lp.glow_start_on()
    lp.glow_stop()
    w.ctl.fire(True, 1.0)
    w.ctl.fire(False)
    w.ctl.frame_path([(10, 10), (20, 10), (20, 20)], laser_pct=1.0)
    spin(0.3)
    return [x for x in mandate if x.startswith("M3") or re.search(r"S(?!0(\D|$))\d", x)]


metti(B1)
check("C1 con il diodo blu tutto come prima: Puntino, Lucciola e filo di laser si accendono", len(accendi()) >= 4
      and lp.b_fire.isEnabled() and lp.b_glow.isEnabled() and "450 nm" in lp.eyes_note.text())
aspetta(lambda: w.ctl.last_status.get("state") == "Idle")
tip = (lp.b_fire.toolTip(), lp.b_glow.toolTip())
for nome, p, n in (("infrarosso", IR, "1064 nm"), ("CO2", CO2, "10600 nm")):
    metti(p)
    acc = accendi()
    aspetta(lambda: w.ctl.last_status.get("state") == "Idle")
    lp.update_running()
    check(f"C2 {nome}: da nessuna strada parte un comando che accende il laser", acc == [], acc)
    check(f"C3 {nome}: pulsanti spenti con il motivo, nota sugli occhiali giusta", not lp.b_fire.isEnabled()
          and not lp.b_glow.isEnabled() and lp.b_fire.toolTip() == lp.b_glow.toolTip() == occhiali.perche_spento()
          and n in lp.eyes_note.text())
ph = getattr(w, "phone", None) or getattr(w, "phone_ctrl", None)
metti(B1)
check("C4 tornando al blu i pulsanti e i loro suggerimenti sono quelli di prima", lp.b_fire.isEnabled()
      and lp.b_glow.isEnabled() and (lp.b_fire.toolTip(), lp.b_glow.toolTip()) == tip, (lp.b_fire.toolTip()[:50],))
lp._glow_warned = True
lp.glow_start_on()
accesa = lp._glow_on
metti(IR)
check("C5 Lucciola accesa e si passa all'infrarosso: si spegne", accesa and not lp._glow_on and mandate[-1] == "M5 S0",
      (accesa, mandate[-3:]))
metti(K40)
check("C6 K40: il motivo resta quello della manopola", "manopola" in lp.b_fire.toolTip())
metti(DUE)
check("C7 due moduli: resta com'era, con i due numeri", lp.b_fire.isEnabled() and "450 nm o 1064 nm" in lp.eyes_note.text())
os.environ.pop("FLC_NO_DIALOGS")
finestre.clear()
panels_machine.confirm_glow(w, 1.0)
panels_machine.confirm_high_pointer(w, 7.0)
dlg = panels_machine.PointerDialog(w.ctl, 1.0, 1000, w)
os.environ["FLC_NO_DIALOGS"] = "1"
check("C8 gli avvisi di Lucciola, Puntino e «Regola il puntino» dicono gli occhiali della macchina attiva",
      len(finestre) == 2 and all("450 nm o 1064 nm" in t for t in finestre)
      and any("450 nm o 1064 nm" in x.text() for x in dlg.findChildren(QLabel)))

# ================================================================ D  potenza costante e finestra di avvio
metti(B1)


def disegna(costante, passate=1):
    doc = Document()
    for x in (40, 90):
        s = RectShape(20, 10, layer=0)
        s.set_transform(QTransform.fromTranslate(x, 60))
        doc.shapes.append(s)
    cs = doc.layer(0)
    cs.mode, cs.constant_power, cs.passes, cs.power_max, cs.speed = "line", costante, passate, 20.0, 1500.0
    return doc


def avvia(doc, p):
    finestre.clear()
    metti(p)
    w.editor.set_document(doc) if hasattr(w.editor, "set_document") else setattr(w.editor, "doc", doc)
    aspetta(lambda: w.ctl.last_status.get("state") == "Idle")
    w.start_job()
    spin(0.2)
    return " ".join(finestre)


t4, t3 = avvia(disegna(False), B1), avvia(disegna(True), B1)
check("D1 «Avvio del lavoro»: occhiali della macchina e niente lente fissa", "occhiali protettivi per 450 nm" in t4
      and "lente" not in t4, t4[-300:])
check("D2 potenza costante: l'avviso c'è con M3 e non con M4", "Potenza costante (M3)" in t3
      and "Potenza costante (M3)" not in t4, t3[:300])
check("D3 con un CO2 la finestra dice 10600 nm", "10600 nm" in avvia(disegna(False), CO2))

# ================================================================ E  ritorni lenti
o = gcode.JobOptions() if hasattr(gcode, "JobOptions") else w.job_options()
veloce, lento, tutto = MachineProfile(), MachineProfile(slow_approach=True), MachineProfile(slow_travel=True)
righe = {k: gcode.generate(disegna(False), p, o).lines for k, p in (("v", veloce), ("l", lento), ("t", tutto))}


def coda(r):
    i = max(n for n, x in enumerate(r) if x.startswith("M5"))
    return [x for x in r[i:] if re.match(r"(G[01] )?[XY]", x)]  # G1 è modale: può non essere ripetuto


check("E1 di serie il ritorno a fine lavoro resta veloce", coda(righe["v"]) and coda(righe["v"])[0].startswith("G0"),
      coda(righe["v"]))
check("E2 con l'avvicinamento lento il ritorno è a laser spento e alla velocità scelta", len(coda(righe["l"])) == 1
      and re.search(r"^(?!G0).*F3000", coda(righe["l"])[0]) and not re.search(r"S[1-9]", coda(righe["l"])[0]),
      coda(righe["l"]))
taglio = {k: r[:max(n for n, x in enumerate(r) if x.startswith("M5"))] for k, r in righe.items()}
fra = [x for x in taglio["l"] if x.startswith("G0")]
check("E3 dentro il lavoro gli spostamenti restano veloci", len(fra) >= 1, fra)
c = w.ctl
metti(veloce)
v0 = c._ritorno(12.5, 30)
metti(lento)
l0 = c._ritorno(12.5, 30)
check("E4 ritorno nelle pause: G0 di serie, G1 S0 alla velocità scelta con l'avvicinamento lento",
      v0 == "G53 G0 X12.500 Y30.000" and l0 == "G53 G1 X12.500 Y30.000 S0 F3000", (v0, l0))


class Stato:
    air = False

    def restore_lines(self, _m=True):
        return ["G0", "M4 S0", "G1 F1500", "S200"]


ses = (c._job_state, c._pause_pos, c._pause_parked, c._cool)
esiti = {}
for k, p in (("v", veloce), ("l", lento)):
    metti(p)
    c._job_state, c._pause_pos, c._pause_parked, c._cool = Stato(), (50.0, 40.0, 0.0), True, None
    esiti[k] = c._resume_lines()
c._job_state, c._pause_pos, c._pause_parked, c._cool = ses
check("E5 ripresa: prima si spegne il laser, poi il ritorno lento, poi movimento, modo, velocità e potenza di prima",
      esiti["l"] == ["M5 S0", "G53 G1 X50.000 Y40.000 S0 F3000", "G0", "M4 S0", "G1 F1500", "S200"]
      and esiti["v"] == ["M5 S0", "G53 G0 X50.000 Y40.000", "G0", "M4 S0", "G1 F1500", "S200"], esiti)

# ================================================================ F  Release solo con le prove verdi
sys.path.insert(0, os.path.join(ROOT, "build"))
import attendi_prove as AP  # noqa: E402


def giro(sha, tree, stato="completed", esito="success"):
    return {"head_sha": sha, "head_commit": {"tree_id": tree}, "status": stato, "conclusion": esito}


J = lambda *g: AP.giudizio(g, "s1", "t1")  # noqa: E731
check("F1 verde: stesso commit, oppure stessi file provati sul ramo", J(giro("s1", "t1")) == "verde"
      and J(giro("altro", "t1")) == "verde" and J(giro("s1", "t1", "in_progress", None), giro("x", "t1")) == "verde")
check("F2 il verde di un codice diverso non vale", J(giro("s0", "t0")) == "manca" and AP.giudizio(
      [{"head_sha": "s0", "status": "completed", "conclusion": "success"}], "s1", "") == "manca")
check("F3 rosso, annullato, in corso", J(giro("s1", "t1", esito="failure")) == "rosso"
      and J(giro("s1", "t1", esito="cancelled")) == "rosso" and J(giro("s1", "t1", "queued", None)) == "aspetta")


def corri(sequenza):
    orol = [0.0]
    it = iter(sequenza)
    ultimo = [None]

    def prendi():
        ultimo[0] = next(it, ultimo[0])
        if isinstance(ultimo[0], Exception):
            raise ultimo[0]
        return ultimo[0]

    e = AP.attendi(prendi, "s1", "t1", dormi=lambda s: orol.__setitem__(0, orol[0] + s), ora=lambda: orol[0],
                   say=lambda *_: None)
    return e, orol[0]


corso, buono, male = [giro("s1", "t1", "in_progress", None)], [giro("s1", "t1")], [giro("s1", "t1", esito="failure")]
check("F4 aspetta il giro in corso e poi decide; un errore di rete non decide niente",
      corri([corso, OSError("giù"), corso, buono])[0] == 0 and corri([corso, male])[0] == 1
      and corri([OSError("giù"), buono])[0] == 0)
e1, e2 = corri([[]]), corri([corso])
check("F5 nessun giro: si arrende dopo 20 minuti; giro che non finisce mai: entro il tempo dell'azione",
      e1[0] == 1 and e1[1] <= 22 * 60 and e2[0] == 1 and e2[1] < 230 * 60, (e1, e2))
yml = leggi(".github", "workflows", "installatore.yml")
rel = yml[yml.index("\n  release:"):]
check("F6 nel file di GitHub la Release dipende dalle prove", "needs.attendi-prove.result == 'success'" in rel[:900]
      and re.search(r"needs: \[[^\]]*attendi-prove\]", rel) and "build/attendi_prove.py" in yml)

# ================================================================ G  sito, README, installatore
import html  # noqa: E402

pag, reg = html.unescape(leggi("docs", "avvertenze.html")), html.unescape(leggi("docs", "galleria-regole.html"))
from freelasercut import galleria  # noqa: E402

manca = []
for lang in ("it", "en"):
    i18n.set_language(lang)
    manca += [p[:40] for p in A.punti() if p not in pag] + [p[:40] for p in galleria.regole() if p not in reg]
i18n.set_language("it")
check("G1 le due pagine del sito hanno lo stesso testo del programma, in italiano e in inglese", not manca, manca)
rd, ind = leggi("README.md"), leggi("docs", "index.html")
check("G2 il README ha gli stessi otto punti", all(f"{n}. {p}" in rd for n, p in enumerate(A.punti(), 1)))
check("G3 avvertenze prima del pulsante del download, regole della Galleria e mappa del sito",
      0 < ind.index('href="avvertenze.html"') < ind.index('id="download"') and ind.count("galleria-regole.html") >= 4
      and all(x in leggi("docs", "sitemap.xml") for x in ("avvertenze.html", "galleria-regole.html")))
check("G4 come segnalare senza il programma, contatto e riesame", all(x in reg for x in (
      "Senza il programma", "Without the program", "riesame", "review", "mailto:freelasercut@gmail.com")))
import prepara_installer as PI  # noqa: E402

fi = PI.scrivi_avvertenze(tempfile.mkdtemp())
raw = open(fi, "rb").read()
check("G5 testo per l'installatore: con il BOM, italiano e inglese", raw.startswith(b"\xef\xbb\xbf")
      and all(A.testo(x).strip() in raw.decode("utf-8-sig").replace("\r\n", "\n") for x in ("it", "en")))
nsi = leggi("build", "installer.nsi")
pg = nsi[nsi.index('MUI_PAGE_LICENSE "stage\\LICENSE"'):nsi.index("!insertmacro MUI_PAGE_DIRECTORY")]
check("G6 installatore: pagina con la casella dopo la licenza, saltata negli aggiornamenti automatici",
      "MUI_LICENSEPAGE_CHECKBOX" in pg and 'MUI_PAGE_LICENSE "stage\\AVVERTENZE.txt"' in pg and "SaltaSeAggiorna" in pg)
acts = w.m_help.actions()
check("G7 Aiuto → Avvertenze e responsabilità, e Lucio la trova", w.acts["avvertenze"] in acts
      and w.show_avvertenze().windowTitle() == "Avvertenze e responsabilità"
      and "limitazione di responsabilità" in motore.lingua("it").domande_comandi.get("avvertenze", []))

from freelasercut.ui import banco as _banco  # noqa: E402

check("G9 rinosp: sul Mac i testi della ricerca dicono ⌘F (anche in tedesco, dove era Strg+F); altrove restano com'erano",
      _banco.tasti_mac("x · Ctrl+F: y", "darwin") == "x · ⌘F: y" and _banco.tasti_mac("Strg+F: alle", "darwin") == "⌘F: alle"
      and _banco.tasti_mac("x · Ctrl+F: y", "win32") == "x · Ctrl+F: y" and _banco.tasti_mac("Ctrl+F", "linux") == "Ctrl+F")

# ================================================================ H  guasti voluti
prima = occhiali.invisibile
c.beam_invisible = False  # come se nessuno dicesse alla scheda che il raggio non si vede
mandate.clear()
c.fire(True, 1.0)
c.fire(False)
check("H1 senza la barriera il laser si accenderebbe: la prova se ne accorge", any(x.startswith("M3") for x in mandate))
sr, c.slow_return = c.slow_return, None
check("H2 senza la velocità scelta il ritorno torna veloce: la prova se ne accorge", "G0" in c._ritorno(1, 1))
c.slow_return = sr
w.ctl.send_line = vero_send
w.ctl.disconnect_port()
w.close()
spin(0.2)
print(f"\n{sum(results)}/{len(results)}")
sys.stdout.flush()
os._exit(0 if all(results) else 1)
