# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.25.2, passi persi negli spostamenti veloci (Evoluzione2, Alberto).

(A) le macchine nuove partono con l'«Avvicinamento lento al disegno», quelle che ci sono già non cambiano; rifare il
profilo («Riconosci la macchina») tiene le zone vietate e tutto quello che ha messo la persona; (B) «Parti da qui» e la ripresa vanno al punto alla
velocità scelta, con le stesse incisioni di prima; (C) la finestra «Avvio del lavoro» lo dice una volta e lo fa togliere;
(D) Lucio e le traduzioni; (E) guasti voluti.
Uso: python tests/test_v252_partenza_lenta.py [classica|banco]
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
sys.path.insert(0, os.path.join(ROOT, "tests"))
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
finestre = []  # (titolo, testo, casella accesa? o None)
SCELTA = {"avvia": True, "spunta": None}


def _exec(self):
    cb = self.checkBox()
    finestre.append((self.windowTitle(), self.text(), cb.isChecked() if cb is not None else None))
    if cb is not None and SCELTA["spunta"] is not None:
        cb.setChecked(SCELTA["spunta"])
    ruolo = QMessageBox.AcceptRole if SCELTA["avvia"] else QMessageBox.RejectRole
    self._auto = next((b for b in self.buttons() if self.buttonRole(b) == ruolo), None)
    return 0


QMessageBox.exec = _exec
QMessageBox.clickedButton = lambda self: getattr(self, "_auto", None)
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Yes))

from freelasercut import lasers, machines, profile_share  # noqa: E402
from freelasercut.core import gcode, resume  # noqa: E402
from freelasercut.core.document import Document, RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.lucio import motore, schede_de, schede_en, schede_it  # noqa: E402
from freelasercut.profile import MachineProfile, config_dir  # noqa: E402
from freelasercut.settings_store import app_settings  # noqa: E402
from freelasercut.ui import dialogs_machine, main_window  # noqa: E402

qs = app_settings()

# ================================================================ A  profili
d = MachineProfile()
check("A1 un profilo letto da un file vecchio resta com'è", d.slow_approach is False and d.approach_note is False)
p = dialogs_machine.use_preset(qs, "Acmer P2 20W")
su = MachineProfile.load(p.path())
check("A2 modello scelto dall'elenco: acceso, a 3000, e da dire", su.slow_approach and su.approach_note
      and su.approach_speed() == 3000.0 and su.travel_speed() is None)
su.slow_approach = su.approach_note = False
su.save()
p = dialogs_machine.use_preset(qs, "Acmer P2 20W")
check("A3 lo stesso modello scelto di nuovo: vale quello che ha deciso la persona", p.slow_approach is False)
p = lasers.create("Laser due", model="Acmer P2 10W")
check("A4 «Aggiungi un laser» da un modello: acceso", MachineProfile.load(p.path()).slow_approach is True)
c = lasers.create("Copia", like=su)
check("A5 copia del laser in uso: come l'originale", c.slow_approach is False and c.approach_note is False)
k = MachineProfile.k40().nuova_macchina()
check("A6 K40: resta com'era", k.slow_approach is False and k.approach_note is False)
g = machines.preset_profile(machines.GALVO_CATALOG[0][0]).nuova_macchina()
check("A7 galvo: resta com'era", g.galvo and g.slow_approach is False)
v = MachineProfile(slow_travel=True).nuova_macchina()
check("A8 con tutti gli spostamenti già lenti non serve", v.slow_approach is False and v.approach_speed() == 3000.0)
old = MachineProfile(slow_travel=True, slow_approach=True, travel_feed=2200.0)
nuovo = MachineProfile()
nuovo.keep_user_orientation(old)
check("A9 rifare il profilo dalla scheda tiene gli spostamenti scelti", (nuovo.slow_travel, nuovo.slow_approach,
      nuovo.travel_feed) == (True, True, 2200.0))

# rifare il profilo («Riconosci la macchina»): resta tutto quello che ha messo la persona
IMPOSTATI = dict(zones=[{"forma": "rett", "x": 50.0, "y": 60.0, "w": 30.0, "h": 20.0, "nome": "perno", "sopra": True}],
                 head_box=[10.0, 20.0, 30.0, 5.0], zone_lift=8.0, zone_lift_tested=8.0, zone_lift_sign=1,
                 zone_zero_noask=True, z_motor=True, af_probe=True, af_distance=9.0, af_travel=21.0, af_feed=150.0,
                 af_slow=33.0, af_toward_minus=False, park_after_home="br", cool_on=True, cool_every_min=12.0,
                 cool_for_min=4.0, cool_auto=False, cool_air_off=False, cool_park=True, target_pct=22.0, target_feed=1800.0,
                 pointer=[12.0, 5.0], kinematics="corexy", axis_cal={"quando": "x"}, axis_redo=["zone"], slow_travel=True,
                 travel_feed=2200.0, slow_approach=True, approach_note=True, margine_giri=20.0,
                 vel_giri=1500.0)
check("A9a la prova guarda tutte le scelte tenute", set(IMPOSTATI) == set(MachineProfile.SCELTE),
      set(IMPOSTATI) ^ set(MachineProfile.SCELTE))
DATI = {3: "1", 30: "1000", 32: "1", 102: "400", 110: "9000", 111: "9000", 130: "420", 131: "400"}
INFO = ["[VER:1.1h.20190830:]", "[MSG:FW:PROVA V1|MB:SCHEDA]"]


def letta(dati=DATI, info=INFO):
    p_ = MachineProfile.from_machine(dict(dati), list(info), base=MachineProfile(name="Rifatta", model="Rifatta"))
    return p_


prima_ = letta()
for k_, v_ in IMPOSTATI.items():
    setattr(prima_, k_, v_)
prima_.scan_offsets, prima_.area_kept, prima_.bordi_toccati = [[3000.0, 0.1]], [420.0, 400.0], {"x0": 3.0}
dopo = letta({**DATI, 110: "8000"})
dopo.keep_user_orientation(prima_)
persi = [k_ for k_, v_ in IMPOSTATI.items() if getattr(dopo, k_) != v_]
check("A9b zone vietate, parcheggio, pause, autofocus e il resto non si perdono", not persi, persi)
check("A9c correzione della scansione e risposte sull'area anche", dopo.scan_offsets == [[3000.0, 0.1]]
      and dopo.area_kept == [420.0, 400.0] and dopo.bordi_toccati == {"x0": 3.0})
check("A9d quello che dice la scheda si aggiorna", dopo.max_rate_x == 8000.0 and dopo.travel() == (420.0, 400.0))
dopo.zones[0]["x"] = 1.0
check("A9e sono copie: cambiare il nuovo non tocca il vecchio", prima_.zones[0]["x"] == 50.0)
for nome, dd, ii in (("un'altra scheda", DATI, ["[VER:1.1f:]", "[MSG:FW:ALTRA|MB:B]"]), ("verso della Z cambiato", {**DATI, 3: "5"}, INFO),
                     ("passi della Z cambiati", {**DATI, 102: "200"}, INFO),
                     ("scheda che non dice la Z", {k_: v_ for k_, v_ in DATI.items() if k_ != 102}, INFO), ("scheda che non si presenta", DATI, [])):
    dopo = letta(dd, ii)
    dopo.keep_user_orientation(prima_)
    check(f"A9f {nome}: le zone restano, la prova dell'alzata è da rifare", len(dopo.zones) == 1 and dopo.zone_lift == 8.0
          and dopo.zone_lift_tested == 0.0 and dopo.zone_lift_sign == 0)
dopo = letta({**DATI, 130: "800"})
dopo.keep_user_orientation(prima_)
check("A9g area cambiata: zone tenute, bordi e risposte sull'area no", len(dopo.zones) == 1 and not dopo.area_kept
      and not dopo.bordi_toccati and dopo.travel() == (800.0, 400.0))
f = os.path.join(tempfile.mkdtemp(), "a" + profile_share.EXT)
q = MachineProfile(name="Condiviso").nuova_macchina()
profile_share.export_profile(q, f)
with open(f, encoding="utf-8") as fh:
    dentro = json.load(fh)["profile"]
letto = profile_share.read_any(f)
check("A10 il profilo condiviso non porta l'avviso, la scelta sì", "approach_note" not in dentro
      and letto.approach_note is False and letto.slow_approach is True)


# ================================================================ B  ripresa
def lavoro(passes=2, **k):
    doc = Document()
    for i in range(4):
        s = RectShape(20, 12)
        s.set_transform(QTransform().translate(60 + i * 55, 120 + (i % 2) * 40))
        s.layer = 0
        doc.shapes.append(s)
    cs = doc.layer(0) if hasattr(doc, "layer") else doc.layers[0]
    cs.mode, cs.passes, cs.speed, cs.power_max = "line", passes, 1500, 50
    return gcode.generate(doc, MachineProfile(**k), gcode.JobOptions(start_from="absolute", finish="origin")).lines


def esegui(lines, x=0.0, y=0.0):
    """Un GRBL piccolo e scritto a parte: -> tratti [(modo, x0, y0, x1, y1, S vera, F)]."""
    mot, s, feed, laser, out = 0, 0.0, None, False, []
    for ln in lines:
        ln = ln.split(";")[0].strip()
        if not ln or ln.startswith("G10"):
            continue
        ws = re.findall(r"([A-Z])(-?\d+(?:\.\d+)?)", ln)
        nx, ny, muove = x, y, False
        for a, b in ws:
            n = float(b)
            if a == "G" and n in (0, 1):
                mot = int(n)
            elif a == "M" and n in (3, 4):
                laser = True
            elif a == "M" and n == 5:
                laser = False
            elif a == "S":
                s = n
            elif a == "F":
                feed = n
            elif a == "X":
                nx, muove = n, True
            elif a == "Y":
                ny, muove = n, True
        if muove:
            assert mot == 0 or feed, "velocità non definita (error:22): " + ln
            out.append((mot, x, y, nx, ny, s if laser and mot == 1 else 0.0, feed if mot == 1 else None))
            x, y = nx, ny
    return out


def accesi(tr_):
    return [t[1:] for t in tr_ if t[5] > 0]


EST = ["G90 G21", "G54", "M4 S0", "G0 X10 Y10", "X20 Y20", "G1 X40 S300 F900", "Y40", "G0 X60", "Y60", "X80",
       "G1 X90 S200", "M5"]
casi = male = 0
for lines in (lavoro(), lavoro(slow_approach=True), lavoro(slow_travel=True), EST):
    for at in range(len(lines)):
        if not resume.can_resume(lines, at)[0]:
            continue
        for back in (0, 5):
            casi += 1
            a = esegui(resume.resume_program(lines, at, back))
            b = esegui(resume.resume_program(lines, at, back, feed=3000.0))
            ok = accesi(a) == accesi(b) and [t[1:5] for t in a] == [t[1:5] for t in b]
            # cambia un tratto solo, il primo: da G0 a G1 spento a 3000 (o nessuno, se prima non c'è una posizione)
            diversi = [i for i, (m, n) in enumerate(zip(a, b)) if m != n]
            if diversi:
                ok &= diversi == [0] and a[0][0] == 0 and b[0][0] == 1 and b[0][5] == 0.0 and b[0][6] == 3000.0
            male += not ok
check(f"B1 ripresa da ogni riga ({casi} casi): stesse incisioni, cambia solo l'andata, lenta e a laser spento",
      casi > 150 and not male, male)
L4 = lavoro()
r0, r1 = resume.resume_program(L4, 30), resume.resume_program(L4, 30, feed=None)
check("B2 con gli spostamenti lenti spenti è identica a prima", r0 == r1 and any(x.startswith("G0 X") for x in r0))
i_m5 = [i for i, x in enumerate(resume.resume_program(L4, 30, feed=3000.0)) if x == "M5 S0"][0]
i_g1 = [i for i, x in enumerate(resume.resume_program(L4, 30, feed=3000.0)) if x.startswith("G1 X")][0]
check("B3 il laser è spento prima di muoversi", i_m5 < i_g1)


# ================================================================ C  finestra
def spin(t=0.05):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def until(fn, t=25.0):
    end = time.time() + t
    while time.time() < end and not fn():
        app.processEvents()
        time.sleep(0.005)
    return fn()


main_window.apply_look(app)
w = main_window.MainWindow()
w.resize(1400, 900)
w.show()
spin(0.4)
ctl = w.ctl
prof = lasers.create("Prova lenta", model="Acmer P2 20W")
w.set_active_profile(prof)
check("C1 la casella del pannello Laser è già accesa", w.laser.slow_approach.isChecked()
      and w.laser.travel_feed.isEnabled() and w.laser.travel_feed.value() == 3000.0)
w.port_combo.setCurrentIndex(w.port_combo.findData(SIM_PORT))
w.toggle_connection(quiet=True)
check("C2 simulatore", until(lambda: ctl.connected and (ctl.last_status or {}).get("state") == "Idle", 10))
ctl.sim.speedup = 30
ctl.home()
check("C3 homing", until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 25))
s = RectShape(30, 20)
s.x, s.y = 90, 90
w.editor.add([s])
spin(0.2)
w.laser.verify_first.setChecked(False)
partiti = []
w._run = lambda lines, *a, **k: partiti.append(list(lines))


def primo(lines):
    return next(x for x in lines if re.match(r"G[01] [XY]", x))


def avvia(avvia_=True, spunta=None, **k):
    finestre.clear()
    partiti.clear()
    SCELTA.update(avvia=avvia_, spunta=spunta)
    w.start_job(**k)
    return finestre[-1] if finestre else None


fin = avvia(avvia_=False)
check("C4 primo avvio: la finestra lo dice, con la casella accesa", fin and "Avvicinamento lento" in fin[1]
      and "3000" in fin[1] and "Spostamenti a vuoto" in fin[1] and fin[2] is True, fin)
check("C5 annullato: niente parte e la prossima volta lo ridice", not partiti and w.profile.approach_note is True)
fin = avvia()
check("C6 avviato: il lavoro parte piano", partiti and primo(partiti[0]).startswith("G1") and "S0 F3000" in primo(partiti[0]),
      partiti and primo(partiti[0]))
check("C7 …e resta scritto che lo sa", w.profile.approach_note is False
      and MachineProfile.load(w.profile.path()).approach_note is False)
fin = avvia()
check("C8 dal secondo avvio la finestra è quella di sempre", fin and fin[2] is None and "Avvicinamento lento" not in fin[1])
w.profile.slow_approach = w.profile.approach_note = True
w._sync_axes()
avvia(spunta=False)
check("C9 spunta tolta: questo lavoro parte già alla velocità massima", partiti and primo(partiti[0]).startswith("G0"),
      partiti and primo(partiti[0]))
su = MachineProfile.load(w.profile.path())
check("C10 …la macchina se lo ricorda e il pannello è d'accordo", su.slow_approach is False and su.approach_note is False
      and not w.laser.slow_approach.isChecked())
w.profile.slow_approach = w.profile.approach_note = True
w._sync_axes()
w.laser.travel_feed.setValue(2000.0)
w.set_slow_travel()
check("C11 chi l'ha già cambiato da sé non riceve l'avviso", w.profile.approach_note is False
      and w.profile.approach_speed() == 2000.0 and avvia()[2] is None)
w.profile.approach_note = True
job = w.build_job()
avvia(job=job)
check("C12 G-code di altri: nessuna casella (non dipende da questa opzione)", finestre and finestre[-1][2] is None)
w.profile.approach_note = False
partiti.clear()
SCELTA.update(avvia=True, spunta=None)
job = w.build_job()
riga = next(i for i, x in enumerate(job.lines) if re.search(r"\bS[1-9]", x)) + 2
w.start_from_line(job, riga)
check("C13 «Parti da qui» usa la velocità del profilo", partiti and "S0 F2000" in primo(partiti[0]), partiti and primo(partiti[0]))
partiti.clear()
w._interrupted, w._interrupted_da, w._interrupted_raw = (list(job.lines), riga), None, None
w.resume_job()
check("C14 «Riprendi» anche", partiti and "S0 F2000" in primo(partiti[0]), partiti and primo(partiti[0]))
w.profile.slow_approach = False
partiti.clear()
w.start_from_line(job, riga)
check("C15 spento: «Parti da qui» come prima", partiti and primo(partiti[0]).startswith("G0"))

# ================================================================ D  Lucio e lingue
DOMANDE = {"it": ("come tolgo l'avvicinamento lento", "la testa parte a velocità massima e perde i passi",
                  "perché la testa va piano all'inizio del lavoro?", "come si disattiva la partenza lenta"),
           "en": ("how do i turn off the slow approach", "why does the head move slowly at the start"),
           "de": ("wie schalte ich die langsame anfahrt aus", "warum fährt der kopf am anfang so langsam")}
male = []
for lg, qq in DOMANDE.items():
    lu = motore.Lucio(lingua=lg)
    for q_ in qq:
        e_, sc = lu.rispondi(q_)
        if e_ != "risposta" or not sc or sc[0]["id"] != "partenza_lenta":
            male.append((lg, q_, e_, [x["id"] for x in sc][:3]))
check("D1 Lucio risponde nelle tre lingue", not male, male)
ids = [[x["id"] for x in m.SCHEDE] for m in (schede_it, schede_en, schede_de)]
check("D2 stesse schede, stesso ordine", ids[0] == ids[1] == ids[2] and "partenza_lenta" in ids[0])
with open(os.path.join(ROOT, "freelasercut", "ui", "main_window.py"), encoding="utf-8") as fh:
    assert "<b>Avvicinamento lento:</b>" in fh.read()
male = []
for lg in ("en", "es", "fr", "pt", "de", "pl", "ru"):
    with open(os.path.join(ROOT, "freelasercut", "locale", lg + ".json"), encoding="utf-8") as fh:
        loc = json.load(fh)
    dial = [v for k_, v in loc.items() if k_.startswith("<b>Avvicinamento lento:</b>")]
    tip = [v for k_, v in loc.items() if k_.startswith("All'avvio del lavoro e del Contorno")]
    if len(dial) != 1 or "{0:g}" not in dial[0] or len(tip) != 1 or loc["Spostamenti a vuoto"].lower() not in dial[0].lower():
        male.append(lg)
check("D3 l'avviso nomina la sezione con il nome che ha in quella lingua (7 lingue)", not male, male)

# ================================================================ E  guasti voluti
vero = MachineProfile.approach_speed
try:
    MachineProfile.approach_speed = lambda self: None
    w.profile.slow_approach = True
    partiti.clear()
    w.start_from_line(job, riga)
    visto1 = partiti and primo(partiti[0]).startswith("G0")
finally:
    MachineProfile.approach_speed = vero
check("E1 guasto: velocità non passata alla ripresa → si vede", visto1)
rotto = [x for x in resume.resume_program(EST, 4, feed=3000.0) if x != "G0"]  # senza il ritorno a G0
sano = resume.resume_program(EST, 4)
check("E2 guasto: G1 lasciato in vigore → si vede", [t[0] for t in esegui(rotto)][1:] != [t[0] for t in esegui(sano)][1:],
      resume.resume_program(EST, 4, feed=3000.0))

# ================================================================ C (seguito)
# «Riconosci la macchina → Applica» con la finestra vera, due volte
from freelasercut.ui.dialogs_machine import MachineWizard  # noqa: E402

w.toggle_connection(quiet=True)
spin(0.4)


def riconosci():
    mw = MachineWizard(w)
    mw._done(dict(baud=115200, banner=["Grbl 1.1h"], info=list(INFO), settings=dict(DATI)),
             machines.PortInfo("COM99", "Prova"))
    mw.name.setText("Riconosciuta")
    mw.apply(connect=False)
    mw.deleteLater()


riconosci()
check("C16 macchina riconosciuta la prima volta: avvicinamento lento acceso e da dire", w.profile.name == "Riconosciuta"
      and w.profile.slow_approach is True and w.profile.approach_note is True, w.profile.name)
w.profile.slow_approach = w.profile.approach_note = False
w.profile.zones, w.profile.park_after_home, w.profile.cool_on = [dict(IMPOSTATI["zones"][0])], "br", True
w.profile.save()
riconosci()
su = MachineProfile.load(w.profile.path())
check("C17 riconosciuta di nuovo: zona vietata, parcheggio, pause e la scelta sull'avvicinamento restano (anche nel file)",
      all(len(x.zones) == 1 and x.park_after_home == "br" and x.cool_on is True and x.slow_approach is False
          for x in (w.profile, su)))
from freelasercut.ui import zone_ui  # noqa: E402

check("C18 …e la zona vale ancora per la testa", zone_ui.guardia(w) is not None)

spin(0.3)
print(f"{sum(results)}/{len(results)} superati", flush=True)
os._exit(0 if all(results) else 1)
