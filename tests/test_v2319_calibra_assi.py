# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19 — «Calibra gli assi» (per tutti dalla 1.0): finestra, lavoro dei segni e scrittura di $100/$101.

Sul simulatore con la meccanica vera
(`sim.mech`): la scheda crede di avere 80 passi/mm, la macchina ne vuole altri. Controlli numerici sui segni incisi.
A condizioni · B lavoro dei segni · C dalla macchina ai conti · D scrittura · E dopo · F rimetti · G non conserva ·
H struttura · I compatibilità · K finestra · X guasti voluti.
Uso: python tests/test_v2319_calibra_assi.py [classica|banco]
"""
import json
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(TMP, "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_LANG"] = "it"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.No)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
RISPOSTA = {"testo": None}  # bottone da premere nelle domande (per testo); None = il primo


def _exec(self):
    bb = {b.text(): b for b in self.buttons()}
    self._auto = bb.get(RISPOSTA["testo"]) if RISPOSTA["testo"] else (self.buttons()[0] if self.buttons() else None)
    return 0


QMessageBox.exec = _exec
QMessageBox.clickedButton = lambda self: getattr(self, "_auto", None)

from freelasercut import admin, machines, profile_share  # noqa: E402
from freelasercut import calibra_assi_scrivi as SCR  # noqa: E402
from freelasercut.core import calibra_assi as CA  # noqa: E402
from freelasercut.core import calibra_assi_lavoro as LAV  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402
from freelasercut.ui import dialogs_calibra_assi as DCA  # noqa: E402
from freelasercut.ui import main_window  # noqa: E402

main_window.apply_look(app)
main_window.CheckResultDialog.exec = lambda self: 0


def spin(t=0.05):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def until(fn, t=30.0):
    end = time.time() + t
    while time.time() < end and not fn():
        app.processEvents()
        time.sleep(0.005)
    return fn()


from freelasercut.ui import dialogs_calibra_assi as DCA  # noqa: E402

w = main_window.MainWindow()
w.resize(1400, 900)
w.show()
spin(0.5)
ctl = w.ctl

# ------------------------------------------------------------------ A condizioni e password
admin.set_unlocked(w.qs, False)
w._apply_admin()
check("A1 1.0, per tutti: senza password la voce si vede", w.acts["axis_calib"].isVisible())
DCA.PER_TUTTI = False
w._apply_admin()
check("A1b rimessa in prova: senza password la voce non si vede e la finestra non si apre",
      not w.acts["axis_calib"].isVisible() and w.calibra_assi_dialog() is None)
menu = w.m_laser_groups.get("Configurazione della macchina")
voci = [a for a in (menu.actions() if menu else [])]
check("A2 la voce sta in «Configurazione della macchina», dopo la correzione della scansione",
      w.acts["axis_calib"] in voci and voci.index(w.acts["axis_calib"]) == voci.index(w.acts["scan_offset"]) + 1)
admin.set_unlocked(w.qs, True)
w._apply_admin()
check("A3 …con la password sì", w.acts["axis_calib"].isVisible())
DCA.PER_TUTTI = True
admin.set_unlocked(w.qs, False)
w._apply_admin()
dlg = w.calibra_assi_dialog()
check("A3b per tutti: la finestra si apre senza password", dlg is not None)
check("A4 macchina non collegata: Avvia spento e la condizione segnata", dlg is not None and not dlg.b_avvia.isEnabled()
      and "✘ Macchina collegata" in dlg.cond.text(), dlg.cond.text() if dlg else None)
p = MachineProfile()
k40 = MachineProfile.k40()
gal = MachineProfile()
gal.galvo = True


class FintoCtl:
    connected, port, homed, job_active, checking, _frame_kind = True, "COM3", True, False, False, None
    last_status = {"state": "Idle"}


f = FintoCtl()
check("A5 tutto a posto: nessuna condizione mancante", SCR.mancanti(f, p) == [])
check("A6 K40 e galvo: «la scheda non ha i passi per millimetro»",
      any("passi per millimetro" in t for t in SCR.mancanti(f, k40)) and any("passi per millimetro" in t for t in SCR.mancanti(f, gal)))
check("A7 rotativo acceso: spenta", SCR.mancanti(f, p, rotativo=True) == ["Rotativo spento"])
f.last_status = {"state": "Alarm"}
check("A8 in allarme: spenta", "Macchina ferma (nessun lavoro, contorno o allarme)" in SCR.mancanti(f, p))
f.last_status, f.job_active = {"state": "Idle"}, True
check("A9 lavoro in corso: spenta", "Macchina ferma (nessun lavoro, contorno o allarme)" in SCR.mancanti(f, p))
f.job_active, f.homed = False, False
check("A10 homing non fatto (macchina con finecorsa): spenta; senza finecorsa non serve",
      SCR.mancanti(f, p) == ["Homing fatto"] and SCR.mancanti(f, MachineProfile(homing=False)) == [])

# ------------------------------------------------------------------ B lavoro dei segni
for (bx, by) in ((400, 400), (381, 305), (135, 145)):
    pr = MachineProfile(bed_x=bx, bed_y=by)
    dx, dy = LAV.distanze(pr)
    job = LAV.build(LAV.Spec(dist_x=dx, dist_y=dy), pr)
    rr = LAV.righe(LAV.Spec(dist_x=dx, dist_y=dy), pr)
    xs = sorted({round(a[0], 3) for asse, a, _b in rr if asse == "X"})
    ys = sorted({round(a[1], 3) for asse, a, _b in rr if asse == "Y"})
    check(f"B1 piano {bx} × {by}: quattro righe, distanze {dx:g} e {dy:g} esatte, tutto nel piano",
          job is not None and len(rr) == 4 and abs(xs[1] - xs[0] - dx) < 1e-9 and abs(ys[1] - ys[0] - dy) < 1e-9
          and job.motion_bounds.right() <= bx + 1e-6 and job.motion_bounds.bottom() <= by + 1e-6, (dx, dy, xs, ys))
pr = MachineProfile(bed_x=400, bed_y=400)
job = LAV.build(LAV.Spec(dist_x=300, dist_y=300), pr)
g0 = [l for l in job.lines if " F3000 S0" in l][:4]
check("B2 ogni riga si raggiunge dalla stessa parte: 5 mm prima, poi lento a laser spento",
      g0 == ["G1 X5.000 Y10.000 F3000 S0", "G1 X305.000 Y10.000 F3000 S0", "G1 X10.000 Y35.000 F3000 S0",
             "G1 X10.000 Y335.000 F3000 S0"] and job.lines.count("G1 X10.000 Y10.000 F300 S0") == 1, g0)
# 1.0: gli spostamenti a vuoto non vanno più alla velocità massima della scheda
import re as _re  # noqa: E402


def _vuoti(j):
    """Le velocità (F) di tutte le righe di movimento a laser spento, e quante righe G0 ci sono."""
    return ([float(_re.search(r"F([\d.]+)", l).group(1)) for l in j.lines if l.startswith("G1 ") and l.endswith(" S0")],
            sum(1 for l in j.lines if _re.match(r"G0\b|G53 G0\b", l)))


ff, n0 = _vuoti(job)
check("B2b nessuna riga G0 in tutto il lavoro: cinque spostamenti a 3000 mm/min (quattro andate e il ritorno) e "
      "quattro avvicinamenti a 300", n0 == 0 and sorted(ff) == [300.0] * 4 + [3000.0] * 5
      and job.lines[-2].startswith("G1 X") and job.lines[-2].endswith(" F3000 S0") and job.lines[-1] == "G54", (ff, n0))
ff, n0 = _vuoti(LAV.build(LAV.Spec(dist_x=300, dist_y=300), MachineProfile(bed_x=400, bed_y=400, vel_giri=1200.0)))
check("B2c con «Movimenti» scelti a 1200 gli spostamenti vanno a 1200", n0 == 0 and max(ff) == 1200.0, ff)
ff, n0 = _vuoti(LAV.build(LAV.Spec(dist_x=300, dist_y=300),
                          MachineProfile(bed_x=400, bed_y=400, travel_feed=9000.0, max_rate_x=2000.0)))
check("B2d mai oltre 3000 né oltre la velocità massima della scheda (qui 2000)", n0 == 0 and max(ff) == 2000.0, ff)
ff, n0 = _vuoti(LAV.build(LAV.Spec(dist_x=300, dist_y=300), MachineProfile(bed_x=400, bed_y=400, travel_feed=9000.0)))
check("B2e spostamenti a vuoto del profilo a 9000: qui restano a 3000", n0 == 0 and max(ff) == 3000.0, ff)
burn = [l for l in job.lines if l.startswith("G1 ") and " S0" not in l]
check("B3 si incide muovendo SOLO l'altro asse", burn == ["G1 Y30.000 F1000 S300", "G1 Y30.000 F1000 S300",
                                                          "G1 X30.000 F1000 S300", "G1 X30.000 F1000 S300"], burn)
check("B4 distanza di serie = la più lunga che sta (CA.distanza_prova); con il calibro al massimo 150 mm",
      LAV.distanze(pr) == (300.0, 250.0) and LAV.distanze(pr, "calibro") == (150.0, 150.0), (LAV.distanze(pr), LAV.distanze(pr, "calibro")))
check("B5 distanza troppo lunga: nessun lavoro", LAV.build(LAV.Spec(dist_x=500, dist_y=300), pr) is None)
check("B6 potenza e velocità del lavoro: quelle date (di serie quelle dei dischi della camera)",
      "S300" in burn[0] and "F1000" in burn[0] and LAV.Spec().potenza == 30.0)
j25 = LAV.build(LAV.Spec(dist_x=300, dist_y=300, spostamento=25), pr)
check("B7 seconda prova: le righe spostate di 25 mm di lato (non si sovrappongono)",
      "G1 Y55.000 F1000 S300" in j25.lines and "G1 X55.000 F1000 S300" in j25.lines)
check("B8 «solo X»: due righe", len(LAV.righe(LAV.Spec(assi=("X",)), pr)) == 2)
check("B9 niente G91 e niente righe «$» nel lavoro; finisce con M5, aria spenta e G54",
      not any("G91" in l or l.startswith("$") for l in job.lines) and job.lines[-1] == "G54" and "M5 S0" in job.lines[-5:])

# ------------------------------------------------------------------ C dalla macchina ai conti, sul simulatore
ctl.connect_port(SIM_PORT, w.profile.baud)
until(lambda: ctl.connected and ctl.board_settings, 20)
sim = ctl.sim
sim.speedup = 60
ctl.home()
until(lambda: ctl.homed, 30)
spin(0.5)
dlg.close()
spin(0.2)
dlg = w.calibra_assi_dialog()
spin(0.6)
check("C0 collegata e homing fatto: tutte le condizioni ✔, Avvia acceso", dlg.b_avvia.isEnabled() and "✘" not in dlg.cond.text(),
      dlg.cond.text())


def incidi(veri, quale="prima", strumento="calibro"):
    """Incide i segni sul simulatore con la meccanica `veri` e misura la distanza vera fra le righe di ogni asse."""
    sim.mech = list(veri)
    sim.burn_marks.clear()
    dlg.strumento.setCurrentIndex(1 if strumento == "calibro" else 0)
    job = LAV.build(dlg.spec(quale), w.profile)
    w._job_is_external = True
    w.start_job(job)
    until(lambda: ctl.job_active, 10)
    until(lambda: not ctl.job_active, 60)
    spin(0.3)
    pts = list(sim.burn_marks)
    # le righe di X sono verticali (x costante), quelle di Y orizzontali (y costante): una riga intera ha tanti punti
    xs, ys = {}, {}
    for px, py in pts:
        xs.setdefault(round(px, 1), []).append((px, py))
        ys.setdefault(round(py, 1), []).append((px, py))
    vert = sorted(sum(q[0] for q in v) / len(v) for v in xs.values() if len(v) >= 30 and max(q[1] for q in v) - min(q[1] for q in v) > 15)
    oriz = sorted(sum(q[1] for q in v) / len(v) for v in ys.values() if len(v) >= 30 and max(q[0] for q in v) - min(q[0] for q in v) > 15)
    return (vert[-1] - vert[0]) if len(vert) >= 2 else None, (oriz[-1] - oriz[0]) if len(oriz) >= 2 else None


dist = (dlg.dist["X"].value(), dlg.dist["Y"].value())
mx, my = incidi((80.0, 80.0))
check("C1 meccanica giusta: le righe incise distano esattamente quanto chiesto (entro 0,01 mm)",
      mx is not None and abs(mx - 150.0) < 0.01 and abs(my - 150.0) < 0.01, (mx, my, dist))
dlg.campi["X"].setText(f"{mx:.2f}".replace(".", ","))
dlg.campi["Y"].setText(f"{my:.2f}")
spin(0.1)
check("C2 scala giusta: «niente da cambiare», Applica spento", dlg.decisione()["esito"] == "niente"
      and not dlg.b_applica.isEnabled() and "Non cambio niente" in dlg.frasi["X"].text(), dlg.decisione())
mx, my = incidi((80.24, 80.24))  # la macchina vuole lo 0,3 % di passi in più: fa lo 0,3 % in meno
dlg.campi["X"].setText(f"{mx:.2f}")
dlg.campi["Y"].setText(f"{my:.2f}")
spin(0.1)
d = dlg.decisione()
check("C3 +0,3 % con il calibro: «applica», passi verso 80,24 (entro l'ultimo decimale della misura)",
      d["esito"] == "applica" and abs(d["passi_nuovi"][0] - 80.24) < 0.03 and dlg.b_applica.isEnabled(), (mx, my, d))
r = CA.valuta(100, 99.7, 80, "righello")
check("C4 lo stesso 0,3 % misurato con il righello su 100 mm: «giusta» (dentro l'incertezza)", r["esito"] == "giusta")
r1 = CA.valuta(150, 146.4, 80, "calibro")
r2 = CA.conferma(r1, CA.valuta(150, 146.5, 80, "calibro"))
check("C5 −2,4 %: prima «conferma», seconda prova concorde → «applica»", r1["esito"] == "conferma" and r2["esito"] == "applica")
check("C6 la metà o il doppio: causa «micropassi o puleggia»",
      CA.valuta(150, 300, 80, "calibro")["causa"] == "micropassi_o_puleggia" == CA.valuta(150, 75.2, 80, "calibro")["causa"])
check("C7 seconda prova discorde → niente da scrivere",
      CA.decidi("ignota", CA.conferma(r1, CA.valuta(150, 148.9, 80, "calibro")), r2)["esito"] == "discordi")
for t in ("", "0", "-3", "abc"):
    dlg.campi["X"].setText(t)
    spin(0.05)
check("C8 campo vuoto, zero, negativo, testo: «non valida», Applica spento", not dlg.b_applica.isEnabled()
      and dlg.frasi["X"].text() == "" and "border" in dlg.campi["X"].styleSheet())
dlg.campi["X"].setText(f"{mx:.2f}")
spin(0.1)

# ------------------------------------------------------------------ D scrittura (finestra → Scrittore → scheda)
sim.steps_mode = "classico"
prima = (float(ctl.board_settings[100]), float(ctl.board_settings[101]))
nuovi = dlg.decisione()["passi_nuovi"]
fine = []
dlg.scrittore.finito.connect(lambda ok, c, m: fine.append((ok, c, m)))
dlg.b_applica.click()
until(lambda: fine, 40)
check("D1 «Applica»: scritti e riletti tutti e due, homing rifatto",
      fine and fine[-1][:2] == (True, "ok") and abs(float(sim.settings[100]) - nuovi[0]) < 1e-9
      and abs(float(sim.settings[101]) - nuovi[1]) < 1e-9 and ctl.homed, (fine, sim.settings[100], sim.settings[101]))
st = dlg.scrittore.storia
check("D2 ordine: lettura, copia, $100, rilettura, $101, rilettura, profilo, homing",
      st[:2] == ["lettura", "copia"] and st.index(f"$100={nuovi[0]:.3f}") < st.index("riletto 100")
      < st.index(f"$101={nuovi[1]:.3f}") < st.index("riletto 101") < st.index("profilo") < st.index("homing"), st)
check("D3 il profilo ha i passi nuovi e la calibrazione", (w.profile.steps_x, w.profile.steps_y) == tuple(nuovi)
      and w.profile.axis_cal.get("prima") == list(prima) and w.profile.axis_cal.get("dopo") == list(nuovi))
# rifai la prova: dopo la calibrazione i segni escono giusti
sim.mech = [80.24, 80.24]
mx2, my2 = incidi((80.24, 80.24), "verifica")
check("D4 «Rifai la prova» dopo la calibrazione: le righe escono giuste (entro 0,05 mm su 150)",
      mx2 is not None and abs(mx2 - 150.0) < 0.05 and abs(my2 - 150.0) < 0.05, (mx2, my2))


def scrivi(nuovi, attesi=None, redo=(), **mod):
    """Scrittore da solo sul simulatore, con un guasto della scheda. -> (ok, codice, messaggio, storia)."""
    for k, v in mod.items():
        setattr(sim, k, v)
    s = SCR.Scrittore(ctl, w.profile, lambda: None)
    out = []
    s.finito.connect(lambda ok, c, m: out.append((ok, c, m)))
    att = attesi or (float(ctl.board_settings[100]), float(ctl.board_settings[101]))
    s.avvia(nuovi, att, redo=redo)
    until(lambda: out, 40)
    for k in mod:
        setattr(sim, k, {"refuse_settings": set(), "steps_write": "ok"}.get(k, getattr(sim, k)))
    return out[-1] + (s.storia,) if out else (None, None, None, s.storia)


until(lambda: ctl.homed, 20)
base = (float(sim.settings[100]), float(sim.settings[101]))
ok, cod, msg, stx = scrivi((80.5, 80.5), refuse_settings={100})
check("D5 $100 rifiutato: niente cambiato e lo dice", (ok, cod) == (False, "rifiutata") and float(sim.settings[100]) == base[0]
      and "non è cambiato niente" in msg, (cod, msg))
ok, cod, msg, stx = scrivi((80.5, 80.5), refuse_settings={101})
check("D6 $101 rifiutato dopo $100 riuscito: $100 torna com'era (tutto o niente)",
      cod == "rifiutata" and abs(float(sim.settings[100]) - base[0]) < 1e-9 and "Ho rimesso $100" in msg, (cod, msg, sim.settings[100]))
ok, cod, msg, stx = scrivi((80.5, 80.5), steps_write="errore12")
check("D7 error:12 (frequenza dei passi): rifiutato, niente cambiato", cod == "rifiutata" and "error:12" in msg
      and float(sim.settings[100]) == base[0], msg)
ok, cod, msg, stx = scrivi((80.5, 80.5), steps_write="ignora")
check("D8 «ok» ma il valore non cambia: lo dice e non tocca il profilo", cod == "non_cambiato"
      and (w.profile.steps_x, w.profile.steps_y) == base, (cod, msg))
check("D9 il profilo non cambia se la rilettura non torna", w.profile.axis_cal.get("dopo") == list(base))
ok, cod, msg, stx = scrivi((80.5, 80.5), attesi=(79.0, 79.0))
check("D10 impostazioni cambiate fra misura e Applica: non scrive niente", cod == "cambiate" and not any(
    x.startswith("$100=") for x in stx), stx)
ctl.sim.setting_writes.clear()
s = SCR.Scrittore(ctl, w.profile, lambda: None, backup=lambda: False)
out = []
s.finito.connect(lambda ok, c, m: out.append(c))
s.avvia((80.5, 80.5), base)
until(lambda: out, 20)
check("D11 copia di sicurezza non riuscita: non scrive niente", out == ["copia"] and not ctl.sim.setting_writes)
SCR.T_RISPOSTA = 1.0
ok, cod, msg, stx = scrivi((80.5, 80.5), steps_write="muta")
SCR.T_RISPOSTA = 5.0
check("D12 nessuna risposta: non dice «niente è cambiato», dà i valori di prima", cod == "nessuna_risposta"
      and "non so se" in msg and f"$100={base[0]:.3f}" in msg, msg)
# la riga senza risposta resta nella coda: si riparte con una connessione nuova
ctl.disconnect_port()
spin(0.5)
ctl.connect_port(SIM_PORT, w.profile.baud)
until(lambda: ctl.connected and ctl.board_settings, 20)
sim = ctl.sim
sim.speedup = 60
ctl.home()
until(lambda: ctl.homed, 30)
spin(0.3)

# ------------------------------------------------------------------ E senza finecorsa, profilo, avvisi
w.profile.homing = False
sim.settings[22] = "0"
ctl.send_line("G0 X40 Y30")
until(lambda: (ctl.head_mpos() or (0, 0))[0] > 39, 20)
spin(0.3)
sim.steps_mode = "classico"
_mandate = []
_send = ctl.send_line
ctl.send_line = lambda riga, *a, **k: (_mandate.append(riga), _send(riga, *a, **k))[1]
ok, cod, msg, stx = scrivi((80.2, 80.2))
ctl.send_line = _send
check("E1 senza finecorsa: prima la testa a MPos 0,0, poi la scrittura", cod == "ok" and stx.index("zero") < stx.index("$100=80.200")
      and abs(ctl.head_mpos()[0]) < 0.02 and abs(ctl.head_mpos()[1]) < 0.02, (cod, stx, ctl.head_mpos()))
check("E1b 1.0: il ritorno allo zero non è un G0 (velocità massima della scheda): G1 a laser spento a 3000 mm/min",
      "G53 G1 X0 Y0 S0 F3000" in _mandate and not any(r.startswith(("G0", "G53 G0")) for r in _mandate), _mandate)
check("E2 a zero passi la posizione resta 0 anche con la scala nuova (modo classico)", abs(sim.pos[0]) < 1e-9 and abs(sim.pos[1]) < 1e-9)
sim.pos = [40.0, 30.0, 0.0]
sim._scrivi_passi(100, "80.4")
check("E3 (perché serve) a 40 mm, scrivendo $100 la posizione in mm cambia da sola: 40 × 80,2 / 80,4",
      abs(sim.pos[0] - 40 * 80.2 / 80.4) < 1e-9, sim.pos)
sim._scrivi_passi(100, "80.2")
sim.pos = [0.0, 0.0, 0.0]
w.profile.homing = True
sim.settings[22] = "1"
ctl.home()
until(lambda: ctl.homed, 30)
pz = MachineProfile(bed_x=400, bed_y=400)
pz.zones = [{"x": 1}]
pz.scan_offsets = [[3000, 0.1]]
check("E4 voci da ricontrollare: solo quelle che esistono", DCA.voci_redo(pz, (0.004, 0.004), {"camera_piano"})
      == ["camera_piano", "zone", "area"] and DCA.voci_redo(MachineProfile(), (0.004, 0.004)) == ["area"]
      and DCA.voci_redo(pz, (0.03, 0.03)) == ["zone", "area", "scansione"] and DCA.voci_redo(MachineProfile(), (-0.004, -0.004)) == [])
check("E5 N = |correzione| × corsa, in su al mezzo millimetro: 0,4 % su 400 → 2 mm, 0,1 % su 400 → 0,5 mm",
      DCA.spostamento_mm(pz, (0.004, 0.0)) == 2.0 and DCA.spostamento_mm(pz, (0.001, 0.0)) == 0.5)
# domanda sulle zone all'avvio di un lavoro
w.profile.zones = []
w.profile.axis_redo = ["zone"]
check("E6 senza zone nessuna domanda", w._zone_dopo_calibrazione(None))
w.profile.zones = [{"tipo": "rett", "x0": 300, "y0": 300, "x1": 310, "y1": 310}]
w.profile.axis_cal = {"correzione": [0.004, 0.004], "prima": [80, 80], "dopo": [80.32, 80.32]}
RISPOSTA["testo"] = "Controlla le zone"
aperte = []
vero_zd = w.zones_dialog
w.zones_dialog = lambda *a, **k: aperte.append(1)
go = w._zone_dopo_calibrazione(None)
check("E7 con zone: «Controlla le zone» non avvia e apre le zone", go is False and aperte == [1] and "zone" in w.profile.axis_redo)
RISPOSTA["testo"] = "Sono giuste, avvia"
go = w._zone_dopo_calibrazione(None)
check("E8 «Sono giuste, avvia»: avvia e non lo chiede più", go is True and "zone" not in w.profile.axis_redo
      and w._zone_dopo_calibrazione(None) is True)
RISPOSTA["testo"] = None
w.zones_dialog = vero_zd
w.profile.zones = []

# ------------------------------------------------------------------ F rimetti i valori di prima
w.profile.axis_cal = {"quando": "2026-12-19T10:00:00", "prima": [80.0, 80.0], "dopo": [float(sim.settings[100]), float(sim.settings[101])],
                      "correzione": [0.0, 0.0]}
w.profile.axis_redo = ["area"]
dlg.close()
spin(0.2)
dlg = w.calibra_assi_dialog()
spin(0.6)
check("F1 riaprendo la finestra c'è «Calibrata il …» con «Rimetti i valori di prima»", dlg.banner.isVisible()
      and "Calibrata il 2026-12-19" in dlg.banner.text() and dlg.b_prima.isEnabled(), dlg.banner.text())
fine = []
dlg.scrittore.finito.connect(lambda ok, c, m: fine.append((ok, c)))
dlg.b_prima.click()
until(lambda: fine, 40)
check("F2 «Rimetti»: scheda e profilo tornano a 80, calibrazione e voci svuotate",
      fine and fine[-1] == (True, "ok") and float(sim.settings[100]) == 80.0 and float(sim.settings[101]) == 80.0
      and w.profile.steps_x == 80.0 and w.profile.axis_cal == {} and w.profile.axis_redo == [], (fine, sim.settings[100]))
until(lambda: ctl.homed, 20)

# ------------------------------------------------------------------ G la scheda che non conserva
w.profile.axis_cal = {"prima": [80.0, 80.0], "dopo": [80.32, 80.32], "correzione": [0.004, 0.004]}
w.banner.hide()
check("G1 riconnessione con i valori di prima: avviso", w._check_axis_cal({100: "80.000", 101: "80.000"}) == "persa"
      and w.banner.isVisible())
w.show_banner("Fai l'homing", "info", [], hint=True)
w._check_axis_cal({100: "80.000", 101: "80.000"})
check("G1b l'avviso passa davanti al suggerimento «Fai l'homing»", "80.000" in w.banner_text.text(), w.banner_text.text())
w.show_banner("Allarme 1", "alarm")
w._check_axis_cal({100: "80.000", 101: "80.000"})
check("G1c …ma non copre un allarme", w.banner_text.text() == "Allarme 1")
w.banner.hide()
check("G2 con i valori nuovi: niente", w._check_axis_cal({100: "80.320", 101: "80.320"}) == "tenuta" and not w.banner.isVisible())
check("G3 con un terzo valore: la calibrazione si dimentica in silenzio", w._check_axis_cal({100: "81.000", 101: "80.000"}) == "altro"
      and w.profile.axis_cal == {})

# ------------------------------------------------------------------ H struttura
check("H1 C nel primo campo di [OPT:…]: CoreXY", CA.cinematica(["[OPT:VNMCZ,15,128]"]) == "corexy")
check("H2 riga [KINEMATICS:CoreXY v2.02] di grblHAL: CoreXY", CA.cinematica(["[KINEMATICS:CoreXY v2.02]"]) == "corexy")
check("H3 nessuna C (anche dopo il «+» di grblHAL): ignota", CA.cinematica(["[OPT:VNZHDL+I,254,2048]"]) == "ignota"
      and CA.cinematica(["[VER:1.1h:]"]) == "ignota")
check("H4 modello CoreXY del catalogo (fonte ufficiale): CoreXY", CA.cinematica([], "Acmer P3 24W", "", machines.COREXY) == "corexy"
      and "Sculpfun E1 12W" in machines.COREXY)
x = CA.valuta(300, 298.8, 80, "calibro")
y = CA.valuta(300, 298.9, 80, "calibro")
dd = CA.decidi("corexy", x, y)
check("H5 CoreXY con X e Y concordi: stesso fattore ai due valori", dd["esito"] == "applica" and dd["passi_nuovi"][0] == dd["passi_nuovi"][1])
y0 = CA.valuta(300, 300.0, 80, "calibro")
check("H6 CoreXY con X e Y diversi: «meccanica», niente scrittura", CA.decidi("corexy", x, y0)["esito"] == "meccanica")
check("H7 struttura ignota e concordi: fattore comune", CA.decidi("ignota", x, y)["passi_nuovi"] == dd["passi_nuovi"])
check("H8 ignota e discordi: domanda; cartesiana detta dalla persona: assi indipendenti",
      CA.decidi("ignota", x, y0)["esito"] == "domanda" and CA.decidi("cartesiana", x, y0)["passi_nuovi"] == (x["passi_nuovi"], 80.0))
w.profile.kinematics = ""
dlg.strumento.setCurrentIndex(1)
dlg.incisa = (300.0, 300.0)
dlg.campi["X"].setText("298,8")
dlg.campi["Y"].setText("300")
spin(0.1)
vis = dlg.domanda.isVisible() and not dlg.b_applica.isEnabled()
for b in dlg.kin.buttons():
    if b.property("kin") == "cartesiana":
        b.click()
spin(0.1)
check("H9 la domanda compare; «un motore muove il ponte» la ricorda nel profilo e Applica si accende",
      vis and w.profile.kinematics == "cartesiana" and dlg.b_applica.isEnabled())
w.profile.kinematics = ""
dlg.campi["X"].clear()
dlg.campi["Y"].clear()

# ------------------------------------------------------------------ I compatibilità
vecchio = os.path.join(TMP, "vecchio.json")
d = MachineProfile().file_dict()
for k in ("kinematics", "axis_cal", "axis_redo"):
    d.pop(k)
with open(vecchio, "w", encoding="utf-8") as fh:
    json.dump(d, fh)
pv = MachineProfile.load(vecchio)
check("I1 profilo di prima: si carica, campi nuovi vuoti", pv.kinematics == "" and pv.axis_cal == {} and pv.axis_redo == [])
pe = MachineProfile()
pe.kinematics, pe.axis_cal, pe.axis_redo = "corexy", {"prima": [80, 80]}, ["zone"]
out = os.path.join(TMP, "x.flcprofile")
profile_share.export_profile(pe, out)
dati = json.load(open(out, encoding="utf-8"))["profile"]
check("I2 il .flcprofile esportato non contiene la calibrazione degli assi",
      not any(k in dati for k in ("kinematics", "axis_cal", "axis_redo")))
from freelasercut.sim import SimSerial  # noqa: E402

s0 = SimSerial()
check("I3 simulatore di serie: meccanica spenta, nessun modo nuovo", s0.mech is None and s0.steps_mode is None
      and s0.steps_write == "ok" and s0.fisica(12.5, 7.0) == (12.5, 7.0))
s0.close()

# ------------------------------------------------------------------ K finestra
dlg.resize(dlg.minimumSizeHint())
check("K1 la finestra sta in 1366 × 768", dlg.minimumSizeHint().width() <= 1366 and dlg.minimumSizeHint().height() <= 740,
      (dlg.minimumSizeHint().width(), dlg.minimumSizeHint().height()))
check("K2 frasi: giusta, applica, discordi, grande con la causa",
      "Non cambio niente" in DCA.frase(CA.valuta(300, 300, 80, "calibro"), 300)
      and "Passi da 80,000 a" in DCA.frase(CA.valuta(300, 298.8, 80, "calibro"), 300)
      and "cinghie" in DCA.frase({"esito": "discordi"}, 300)
      and "micropassi" in DCA.frase(CA.valuta(150, 300, 80, "calibro"), 150))
check("K3 numeri con la virgola o il punto", DCA.numero("298,4") == 298.4 == DCA.numero(" 298.4 ") and DCA.numero("x") is None)
tutti = []
w._find_actions = getattr(w, "_find_actions", None)
check("K4 chiudere la finestra non scrive niente (nessuna scrittura in corso)", not dlg.scrittore.occupato)

# ------------------------------------------------------------------ X guasti voluti
# X1 rilettura tolta: un «ok» che non cambia il valore verrebbe preso per buono
vera = SCR.Scrittore._dopo_rilettura
SCR.Scrittore._dopo_rilettura = lambda self, n: self._prossimo(n)
ok, cod, msg, stx = scrivi((80.5, 80.5), steps_write="ignora")
SCR.Scrittore._dopo_rilettura = vera
check("X1 guasto: rilettura tolta — D8 se ne accorge (il profilo cambierebbe senza che la scheda abbia il valore)",
      cod == "ok" and float(sim.settings[100]) != 80.5)
until(lambda: ctl.homed, 20)
w.profile.steps_x = w.profile.steps_y = 80.0
# X2 ritorno tolto: dopo il rifiuto di Y, X resterebbe nuovo
vera = SCR.Scrittore._annulla
SCR.Scrittore._annulla = lambda self, c, m: self._fine(False, c, m)
ok, cod, msg, stx = scrivi((80.5, 80.5), refuse_settings={101})
SCR.Scrittore._annulla = vera
check("X2 guasto: ritorno ai valori di prima tolto — D6 se ne accorge", float(sim.settings[100]) == 80.5)
sim.settings[100] = "80.000"
# X3 scrittura prima di andare a zero (senza finecorsa)
w.profile.homing = False
sim.pos = [40.0, 30.0, 0.0]
vera = SCR.Scrittore._dopo_controllo
SCR.Scrittore._dopo_controllo = lambda self: (self.storia.append("lettura"), self._copia())
ok, cod, msg, stx = scrivi((80.2, 80.2))
SCR.Scrittore._dopo_controllo = vera
check("X3 guasto: scrittura senza tornare a zero — E1 se ne accorge (la posizione salta)", "zero" not in stx
      and abs(sim.pos[0] - 40.0) > 0.05, (stx, sim.pos))
w.profile.homing = True
sim.settings[100] = sim.settings[101] = "80.000"
sim.pos = [0.0, 0.0, 0.0]
ctl.home()
until(lambda: ctl.homed, 30)
# X4 homing saltato
vera = SCR.Scrittore._profilo


def senza_homing(self):
    self.storia.append("profilo")
    self._fine(True, "ok", "")


SCR.Scrittore._profilo = senza_homing
ok, cod, msg, stx = scrivi((80.1, 80.1))
SCR.Scrittore._profilo = vera
check("X4 guasto: homing saltato — D2 se ne accorge (nessun «homing» nella storia, posizione ancora creduta buona)",
      "homing" not in stx and ctl.homed)
sim.settings[100] = sim.settings[101] = "80.000"
# X5 CoreXY trattata da cartesiana
check("X5 guasto: CoreXY trattata da cartesiana — H6 se ne accorge", CA.decidi("cartesiana", x, y0)["esito"] == "applica")
# X6 soglia dell'incertezza spenta
vero_s = dict(CA.STRUMENTI)
CA.STRUMENTI["righello"] = 0.0
check("X6 guasto: incertezza a zero — C4 se ne accorge (0,3 % col righello diventerebbe «applica»)",
      CA.valuta(100, 99.7, 80, "righello")["esito"] == "applica")
CA.STRUMENTI.update(vero_s)
# X7 «Applica» acceso con esito «conferma»
vera = CA.decidi
CA.decidi = lambda cin, rx=None, ry=None: {"esito": "applica", "passi_nuovi": (82.0, 82.0), "correzione": (0.025, 0.025)}
dlg.campi["X"].setText("146,4")
dlg.campi["Y"].setText("146,4")
spin(0.1)
dlg._aggiorna()
acceso = dlg.b_applica.isEnabled()
CA.decidi = vera
dlg._aggiorna()
check("X7 guasto: decisione che salta la conferma — il pulsante si accenderebbe (C5 lo vieta)",
      acceso and not dlg.b_applica.isEnabled())
dlg.campi["X"].clear()
dlg.campi["Y"].clear()
# X8 voce visibile senza password, con la funzione rimessa in prova
DCA.PER_TUTTI = False
admin.set_unlocked(w.qs, False)
w._apply_admin()
w.acts["axis_calib"].setVisible(True)
check("X8 guasto: voce visibile senza password — A1 se ne accorge (e la finestra comunque non si apre)",
      w.acts["axis_calib"].isVisible() and w.calibra_assi_dialog() is None)
DCA.PER_TUTTI = True
admin.set_unlocked(w.qs, True)
w._apply_admin()
# X9 scrittura con il rotativo acceso / in allarme (lo Scrittore ricontrolla da solo)
s = SCR.Scrittore(ctl, w.profile, lambda: None, rotativo=lambda: True)
out = []
s.finito.connect(lambda ok, c, m: out.append(c))
s.avvia((80.5, 80.5), (80.0, 80.0))
check("X9 rotativo acceso: lo Scrittore non scrive nemmeno chiamato direttamente", out == ["condizioni"])
sim.state = "Alarm"
spin(0.6)
s = SCR.Scrittore(ctl, w.profile, lambda: None)
out = []
s.finito.connect(lambda ok, c, m: out.append(c))
s.avvia((80.5, 80.5), (80.0, 80.0))
check("X10 in allarme: lo Scrittore non scrive", out == ["condizioni"])
sim.state = "Idle"
spin(0.6)
# X11 profilo aggiornato prima della rilettura (guasto): con «ignora» il profilo direbbe un valore che la scheda non ha
w.profile.steps_x = 80.0
vera = SCR.Scrittore._scrivi


def scrivi_e_profilo(self, n):
    self.profile.steps_x = self.nuovi[0]
    return vera(self, n)


SCR.Scrittore._scrivi = scrivi_e_profilo
ok, cod, msg, stx = scrivi((80.5, 80.5), steps_write="ignora")
SCR.Scrittore._scrivi = vera
check("X11 guasto: profilo cambiato prima della rilettura — D9 se ne accorge", w.profile.steps_x == 80.5 and cod == "non_cambiato")
w.profile.steps_x = 80.0
# X12 lettura fresca saltata
vera = SCR.Scrittore._leggi
SCR.Scrittore._leggi = lambda self, perche: self._dopo_controllo() if perche == "controllo" else vera(self, perche)
ok, cod, msg, stx = scrivi((80.5, 80.5), attesi=(79.0, 79.0))
SCR.Scrittore._leggi = vera
check("X12 guasto: lettura fresca saltata — D10 resta valida perché si confronta con l'ultima lettura (la prova lo mostra)",
      cod == "cambiate")
sim.settings[100] = sim.settings[101] = "80.000"

# ------------------------------------------------------------------ L Lucio la sa spiegare (domande scritte per la prova)
from freelasercut.lucio.motore import Lucio  # noqa: E402

DOMANDE = {"it": ("come si tarano gli assi", "come tarare gli assi del laser", "calibrare assi x e y", "devo correggere i passi per mm",
                  "ho fatto un quadrato da 100 e misura 99", "come rimetto i passi di prima dopo la calibrazione degli assi"),
           "en": ("how do I calibrate the axes", "my 100 mm square measures 99", "fix the steps per mm of the axes"),
           "de": ("wie kalibriere ich die achsen", "achsen x und y kalibrieren", "mein quadrat von 100 mm misst 99")}


def prima_scheda(lg, d):
    e, s_ = Lucio(lingua=lg).rispondi(d)
    return e, [x["id"] for x in s_][:2]


male = [(lg, d, prima_scheda(lg, d)) for lg, dd in DOMANDE.items() for d in dd
        if prima_scheda(lg, d)[0] not in ("risposta", "chiedi") or prima_scheda(lg, d)[1][:1] != ["calibra_assi"]]
check("L1 Lucio: le domande sugli assi, in tre lingue, trovano per prima la scheda con i passi (o la propongono)", not male, male)
passi = {lg: next(s_ for s_ in __import__(f"freelasercut.lucio.schede_{lg}", fromlist=["SCHEDE"]).SCHEDE
                  if s_["id"] == "calibra_assi")["risposta"] for lg in DOMANDE}
check("L2 …i sette passi ci sono tutti, con gli occhiali e il modo di tornare indietro",
      all(all(f"{n}) " in t for n in range(1, 8)) for t in passi.values()) and "occhiali" in passi["it"]
      and "goggles" in passi["en"] and "Schutzbrille" in passi["de"] and "Rimetti i valori di prima" in passi["it"])

dlg.close()
ctl.disconnect_port()
w.editor.dirty = False
w.close()
ok = sum(results)
print(f"\n{ok}/{len(results)} controlli superati [{UI}]")
sys.exit(0 if ok == len(results) else 1)
