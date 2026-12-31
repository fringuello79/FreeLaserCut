# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Test automatici di FreeLaserCut sul simulatore.  Uso:  python tests/run_tests.py [--camera]"""
import math
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="flc_test_")
os.environ["FLC_NO_FIRST_RUN"] = "1"
os.environ.setdefault("FLC_UI", "classica")  # le suite storiche provano la finestra classica; il Banco ha test_v07

import numpy as np  # noqa: E402
from PySide6.QtCore import QCoreApplication  # noqa: E402

from freelasercut import gcode_preview  # noqa: E402
from freelasercut.grbl import SIM_PORT, GrblController, parse_status  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402

app = QCoreApplication.instance() or QCoreApplication([])
results = []


def spin(sec):
    t = time.time()
    while time.time() - t < sec:
        app.processEvents()
        time.sleep(0.01)


def check(name, cond, info=""):
    results.append((name, bool(cond)))
    print(f"  {'OK ' if cond else 'KO '} {name} {info}")


def test_parsers():
    st = parse_status("<Run|WPos:1.000,2.000,0.000|FS:1200,500|WCO:5,5,0>", [0, 0, 0])
    check("parse_status WPos->MPos", st["MPos"][:2] == [6.0, 7.0] and st["power"] == 500)
    pv = gcode_preview.parse(["G21 G90", "M4", "G0 X10 Y10", "G1 X20 Y10 S500 F600", "G2 X20 Y10 I-5 J0", "M5"])
    check("preview ingombro", abs(pv.width - 10) < 0.01 and abs(pv.min_x - 10) < 1e-6, f"{pv.width:.2f}x{pv.height:.2f}")
    check("preview arco", abs(pv.cut_len - (10 + 2 * math.pi * 5)) < 0.2, f"{pv.cut_len:.2f} mm")
    st = parse_status("<Idle|MPos:120.000,80.000,0.000|WPos:20.000,30.000,0.000|FS:0,0|Pn:P>", [0, 0, 0])
    check("WCO ricavato da MPos-WPos (formato B1)", st["WCO"][:2] == [100.0, 50.0])
    prof = MachineProfile()
    prof.accel_x = prof.accel_y = 500
    prof.max_rate_x = prof.max_rate_y = 36000
    pv = gcode_preview.parse(["G90", "M4", "G1 X100 S500 F6000", "M5"], profile=prof)
    check("stima tempi con accelerazione", abs(pv.seconds - 1.2) < 1e-6, f"{pv.seconds:.3f} s (atteso 1.200)")
    info = ["[LGT V1.2.3]", "[VER:1.1.2023080801:]", "[OPT:VPH,63,256]", "[MSG:FW:LGT V1.2.3|MB:LS_ESP32]"]
    p = MachineProfile.from_machine({30: "1000.000", 32: "1", 130: "450.000", 131: "440.000"}, info)
    check("identità firmware B1", p.vendor_fw == "LGT V1.2.3" and p.board == "LS_ESP32" and p.rx_buffer == 256)


def test_machine(glitch=False):
    os.environ["FLC_SIM_GLITCH"] = "1" if glitch else "0"
    tag = " [report a metà riga]" if glitch else ""
    c = GrblController()
    got = {}
    c.settings_ready.connect(lambda d: got.__setitem__("settings", d))
    c.info_ready.connect(lambda d: got.__setitem__("info", d))
    c.error_raised.connect(lambda *a: got.setdefault("errors", []).append(a[0]))
    c.job_finished.connect(lambda ok, m: got.__setitem__("job", ok))
    check("connessione al simulatore" + tag, c.connect_port(SIM_PORT))
    spin(2.5)
    sets = got.get("settings", {})
    check("lettura $$" + tag, len(sets) >= 60 and all("<" not in v for v in sets.values()), f"{len(sets)} parametri")
    check("lettura $I" + tag, any("VER" in l for l in got.get("info", [])))
    check("buffer RX 256 letto da $I", c.rx_buffer == 254, str(c.rx_buffer))
    p = MachineProfile.from_machine(got["settings"], got["info"])
    check("profilo B1 dai valori letti", p.bed_x == 450 and p.s_max == 1000 and p.laser_mode and p.accel_x == 500)
    homed = {}
    c.homed_changed.connect(lambda h, n: homed.update(h=h, n=n))
    c.home()
    spin(1.2)
    check("homing riconosciuto, coordinate positive", homed.get("h") is True and homed.get("n") is False)
    c.jog(50, 30, 12000)
    spin(1.2)
    check("jog", c.last_status["MPos"][:2] == [50.0, 30.0], str(c.last_status["MPos"]))
    c.jog(-500, 0)
    spin(0.5)
    check("jog fuori area rifiutato (error:15)", 15 in got.get("errors", []))
    c.goto_machine(200, 100, 20000)
    spin(1.5)
    c.set_work_origin()
    spin(0.6)
    check("origine di lavoro (WCO)", np.allclose(c.wco, (200, 100), atol=0.01), str(c.wco))
    job = ["G90 G21", "M4 S0"] + [f"G1 X{i % 20} Y{(i // 20) % 2} S300 F12000" for i in range(300)] + ["M5"]
    c.stream_job(job)
    t = time.time()
    while "job" not in got and time.time() - t < 60:
        spin(0.1)
    check("streaming 303 righe" + tag, got.get("job") is True, f"{time.time() - t:.1f}s")
    c.disconnect_port()
    spin(0.3)


def test_negative_space():
    os.environ["FLC_SIM_GLITCH"] = "0"
    os.environ["FLC_SIM_NEGATIVE"] = "1"
    c = GrblController()
    homed = {}
    c.homed_changed.connect(lambda h, n: homed.update(h=h, n=n))
    c.connect_port(SIM_PORT)
    spin(2.5)
    c.home()
    t = time.time()
    while "h" not in homed and time.time() - t < 40:  # 0.20.7: il Mac di GitHub è più lento, 15 s non bastavano
        spin(0.1)
    check("homing in coordinate negative riconosciuto", homed.get("n") is True, str(c.last_status.get("MPos")))
    p = MachineProfile()
    p.negative_space = True
    mx, my = p.to_machine(300, 200)
    c.goto_machine(mx, my, 20000)
    t = time.time()  # 0.20.7: aspetta che arrivi (al massimo 15 s), non un tempo fisso
    while time.time() - t < 15:
        spin(0.25)
        bx, by = p.to_bed(*c.last_status["MPos"][:2])
        if abs(bx - 300) < 0.01 and abs(by - 200) < 0.01 and c.last_status.get("state", "Idle") == "Idle":
            break
    bx, by = p.to_bed(*c.last_status["MPos"][:2])
    check("vai-qui sul piano con coordinate negative", abs(bx - 300) < 0.01 and abs(by - 200) < 0.01, f"piano {bx:.1f},{by:.1f}")
    c.disconnect_port()
    spin(0.3)
    os.environ["FLC_SIM_NEGATIVE"] = "0"


def test_camera():
    from freelasercut.camera import AutoCam, SimCamera

    for occlude, negative in ((False, False), (True, False), (False, True)):
        os.environ["FLC_SIM_NEGATIVE"] = "1" if negative else "0"
        c = GrblController()
        c.connect_port(SIM_PORT)
        spin(2.0)
        c.home()
        spin(1.0 if not negative else 12.0)
        prof = MachineProfile()
        prof.negative_space = negative
        cam = SimCamera(c.sim, occlude=occlude)
        spin(0.5)
        ac = AutoCam(c, cam, prof, grid_n=5, method="auto")
        res = {}
        ac.need_user.connect(lambda m, ac=ac: ac.continue_())
        ac.finished.connect(lambda m, msg: res.update(model=m, msg=msg))
        ac.start()
        t = time.time()
        while "msg" not in res and time.time() - t < 400:
            spin(0.1)
        m = res.get("model")
        name = "AutoCam " + ("bersaglio (testa che copre il puntino)" if occlude else "puntino laser")
        name += " · coordinate negative" if negative else ""
        if m is None:
            check(name, False, res.get("msg", "timeout"))
        else:
            rng = np.random.default_rng(3)
            pts = np.column_stack([rng.uniform(5, 445, 300), rng.uniform(5, 435, 300)])
            err = np.linalg.norm(m.img_to_bed(cam.true_img(pts)) - pts, axis=1)
            check(name, err.max() < 0.6, f"errore vero max {err.max():.2f} mm, medio {err.mean():.2f} mm")
        cam.close()
        c.disconnect_port()
        spin(0.3)
    os.environ["FLC_SIM_NEGATIVE"] = "0"
    # camera montata bassa: vede solo una fascia del piano, la testa copre il puntino
    c = GrblController()
    c.connect_port(SIM_PORT)
    spin(2.0)
    c.home()
    spin(1.0)
    cam = SimCamera(c.sim, occlude=True, view=1.45)
    spin(0.5)
    ac = AutoCam(c, cam, MachineProfile(), grid_n=5, method="target")
    res = {}
    ac.need_user.connect(lambda m: ac.continue_())
    ac.finished.connect(lambda m, msg: res.update(model=m, msg=msg))
    ac.start()
    t = time.time()
    while "msg" not in res and time.time() - t < 400:
        spin(0.1)
    m = res.get("model")
    if m is None or m.valid is None:
        check("AutoCam con camera bassa (vede solo una parte del piano)", False, res.get("msg", "timeout"))
    else:
        vx, vy, vw, vh = m.valid
        rng = np.random.default_rng(4)
        pts = np.column_stack([rng.uniform(vx + 5, vx + vw - 5, 300), rng.uniform(vy + 5, vy + vh - 5, 300)])
        tp = cam.true_img(pts)
        ok = (tp[:, 0] > 5) & (tp[:, 0] < cam.W - 5) & (tp[:, 1] > 5) & (tp[:, 1] < cam.H - 5)
        err = np.linalg.norm(m.img_to_bed(tp[ok]) - pts[ok], axis=1)
        check("AutoCam con camera bassa (vede solo una parte del piano)", err.max() < 0.6 and "alzala" in res["msg"],
              f"zona {vw:.0f}×{vh:.0f} mm, errore max {err.max():.2f} mm")
    cam.close()
    c.disconnect_port()
    spin(0.3)


PARALLEL = 1  # quante suite insieme (0.18.16): 1 = una alla volta, come sempre; GitHub ne fa girare 4
_queue = []  # suite in attesa quando girano insieme: (nome, etichetta, argomenti)


# ---------------------------------------------------------------- indice delle prove per area (0.19.2)
# Le suite hanno il nome della versione in cui sono nate (test_v07, test_v1817_wifi…): comodo per la storia, ma non
# si vede quali parti del programma sono coperte. tests/INDICE.md le raggruppa per area, a partire dalle descrizioni
# scritte qui sotto nelle chiamate run_suite(); si rigenera da solo a ogni lancio di questo file.
AREAS = (
    ("Wi-Fi, rete e telefono", ("wi-fi", "wifi", " rete", "telefono")),
    ("Telecamera e guardia fiamme", ("telecamer", "camera", "autocam", "fiamm")),
    ("Nesting e piani di lavoro", ("nesting", "piani di lavoro", "più pannelli")),
    ("Materiali", ("material",)),
    ("Foto e immagini", ("foto", "immagin", "mezzetinte", "retino", "schizzo", "ritratto", "effetti")),
    ("Lavoro e G-code", ("g-code", "verifica", "flusso completo", "contorno", "anteprima", "rotativo", "scansione",
                         "aria", "override", "tagli", "preparazione del lavoro")),
    ("Macchina, connessione e profili", ("macchina", "scheda", "porta", "homing", "g55", "esp32", "modelli", "profil",
                                         "assi", "cnc", "swift", "ray5", "mecpow", "controller", "lucciola",
                                         "puntino", "testa", "area di lavoro", "risposte", "catalogo", "autofocus",
                                         "sonda")),
    ("Disegno e modifica", ("editor", "forme", "nodi", "forbici", "testo", "raggio", "distanz", "selezione", "aggancio",
                            "gerber", "codici", "qr", "puzzle", "scultura", "rilievo", "stampa e taglia", "lbrn",
                            "strumento")),
    ("Interfaccia", ("interfaccia", "banco", "menu", "lingue", "aspetto", "guida", "barra", "linguette", "scorciatoie",
                     "preferenze", "schermi", "segni del piano", "suggerimenti", "nomi sotto", "tema")),
    ("Avvio, installazione, aggiornamenti e assistenza", ("avvio", "install", "aggiorn", "rapporto", "uscita", "chius",
                                                          "processori", "makerhub", "pacchetti", "prove", "youtube",
                                                          "ricevitore")),
)


def suite_list(path=None):
    """[(file, descrizione, argomento)] letti dalle chiamate run_suite() di questo file, nell'ordine."""
    import re

    text = open(path or os.path.abspath(__file__), encoding="utf-8").read()
    pat = re.compile(r'^\s*run_suite\("([^"]+)",\s*"((?:[^"\\]|\\.)*)"(?:,\s*"([^"]*)")?\)', re.M)
    return [(m.group(1), m.group(2).replace('\\"', '"'), m.group(3) or "") for m in pat.finditer(text)]


def index_text(suites=None):
    suites = suite_list() if suites is None else suites
    groups = {name: [] for name, _k in AREAS}
    groups["Altro"] = []
    for f, label, arg in suites:
        low = (label + " " + f).lower()
        area = next((name for name, keys in AREAS if any(k in low for k in keys)), "Altro")
        groups[area].append((f, label, arg))
    out = ["# Prove automatiche di FreeLaserCut, per area", "",
           "Generato da `tests/run_tests.py` (non modificare a mano): ogni suite sta nell'area della sua descrizione.",
           f"Suite: {len(suites)}. Lancio completo: `python tests/run_tests.py`; una sola: `python tests/<file> [banco]`.", ""]
    for name, items in groups.items():
        if not items:
            continue
        out += [f"## {name} ({len(items)})", ""]
        out += [f"- `{f}`{' (Banco)' if arg == 'banco' else f' ({arg})' if arg else ''}: {label}" for f, label, arg in items]
        out.append("")
    return "\n".join(out)


def write_index():
    """Aggiorna tests/INDICE.md se è cambiato. -> True se l'ha riscritto. Non fa mai fallire le prove."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "INDICE.md")
    try:
        text = index_text()
        old = open(path, encoding="utf-8").read() if os.path.exists(path) else None
        if old != text:
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
            return True
    except OSError:
        pass
    return False


# 0.20.0: suite lente (secondi): sui server di GitHub la camera della testa simulata supera i 900 s
SLOW = {"test_v200_camera_testa.py": 2400, "test_v202_camera_testa.py": 2400,  # 0.20.6: casi «grandangolo» e «lente»
        # 1.0: una ventina di calibrazioni simulate dall'inizio alla fine; su Windows, da sola, arriva a 895 s
        "test_v252_giri_prudenti.py": 2400}


def parallel_from(argv, env):
    """Quante suite far girare insieme: «--insieme N» oppure la variabile FLC_PROVE_INSIEME; fra 1 e 16."""
    text = env.get("FLC_PROVE_INSIEME", "1")
    if "--insieme" in argv and argv.index("--insieme") + 1 < len(argv):
        text = argv[argv.index("--insieme") + 1]
    try:
        return max(1, min(16, int(text)))
    except ValueError:
        return 1


def _run_one(name, args):
    """Una suite in un processo a parte. -> (codice d'uscita, uscita, errori)"""
    import subprocess

    # UTF-8 esplicito: su Windows l'uscita catturata sarebbe in cp1252 e "×", "Δ", "→" farebbero cadere la suite
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PYTHONFAULTHANDLER="1")
    # preferenze pulite per ogni prova: su Windows il registro è in comune e una prova lasciava valori alla successiva
    env["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
    # 0.23.18: ogni lavoro riusato (core/riuso) viene confrontato riga per riga con uno preparato da zero: una
    # differenza scrive «RIUSO DIVERSO» e la suite fallisce. Così tutte le suite provano anche il riuso
    env.setdefault("FLC_PROVA_RIUSO", "1")
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), name)
    limit = SLOW.get(name, 900)  # 0.20.0: le calibrazioni simulate della camera della testa sui server di GitHub
    if sys.platform == "darwin":  # 0.20.8: il Mac di GitHub è una macchina virtuale con 3 processori e senza scheda grafica
        limit *= 2
    try:
        r = subprocess.run([sys.executable, path, *args], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", env=env, timeout=limit)
    except subprocess.TimeoutExpired as ex:
        out = ex.stdout if isinstance(ex.stdout, str) else (ex.stdout or b"").decode("utf-8", "replace")
        return 124, out, f"tempo scaduto ({limit} s)"
    return r.returncode, r.stdout or "", r.stderr or ""


RIUSO_DIVERSO = "RIUSO DIVERSO"  # scritto da core/riuso.segnala_diverso


def _failed(rc, out):
    return rc != 0 or RIUSO_DIVERSO in out or any(l.strip().startswith("KO") for l in out.splitlines())


def _report(name, label, rc, out, err):
    print(label)
    for line in out.splitlines():
        if line.strip().startswith(("OK", "KO")):
            print("  " + line.strip())
            results.append((line.strip(), line.strip().startswith("OK")))
    if RIUSO_DIVERSO in out:  # 0.23.18: anche se la suite ha preso l'eccezione e ha continuato
        riga = next(l for l in out.splitlines() if RIUSO_DIVERSO in l)
        print("  KO  lavoro riusato diverso da quello preparato da zero: " + riga.strip()[:400])
        results.append((name + " riuso", False))
    if rc != 0 and not any(l.strip().startswith("KO") for l in out.splitlines()):
        print(f"  KO  la suite si è interrotta (codice {rc}):\n" + (err or "")[-2500:])
        results.append((name, False))


TIMES = {}  # 0.21.2: secondi per suite («nome argomenti»), per l'elenco delle più lente in fondo
RETRIED = []  # 0.21.2: suite fallite insieme alle altre e riprovate da sole, con l'esito


def _timed(runner, name, args):
    t0 = time.time()
    try:
        return runner(name, args)
    finally:
        key = " ".join((name, *args))
        TIMES[key] = TIMES.get(key, 0.0) + time.time() - t0


def timing_summary(n=10):
    """0.21.2 (voce 2 della coda: su GitHub il giro di Windows è arrivato a 51 minuti su 60): le suite riprovate da
    sole e le n più lente, da leggere in fondo al registro quando un giro dura più del solito. -> testo"""
    lines = []
    if RETRIED:
        lines.append("Suite riprovate da sole: " + ", ".join(f"{k} ({'riuscita' if ok else 'fallita'})" for k, ok in RETRIED))
    if TIMES:
        top = sorted(TIMES.items(), key=lambda kv: -kv[1])[:n]
        lines.append(f"Le {len(top)} più lente: " + ", ".join(f"{k} {v:.0f} s" for k, v in top))
        lines.append(f"Tempo di tutte le suite sommato: {sum(TIMES.values()) / 60:.1f} min")
    return "\n".join(lines)


def run_suite(name, label, *args):
    if PARALLEL <= 1:
        _report(name, label, *_timed(_run_one, name, args))
    else:
        _queue.append((name, label, args))  # girano insieme alla fine: vedi flush()


def flush(runner=None):
    """Fa girare le suite in coda, PARALLEL alla volta, e le riporta nell'ordine di sempre.
    Una suite che fallisce mentre gira insieme ad altre viene riprovata da sola, e conta la seconda volta: così il
    carico della macchina non fa diventare rossa una prova buona, e una prova rotta resta rossa."""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    runner = runner or _run_one
    todo, outs = list(_queue), {}
    del _queue[:]
    if not todo:
        return
    with ThreadPoolExecutor(PARALLEL) as ex:
        futs = {ex.submit(_timed, runner, n, a): i for i, (n, _l, a) in enumerate(todo)}
        for k, f in enumerate(as_completed(futs), 1):
            outs[futs[f]] = f.result()
            print(f"  [{k}/{len(todo)}] {todo[futs[f]][0]} {' '.join(todo[futs[f]][2])}".rstrip(), flush=True)
    for i, (name, label, args) in enumerate(todo):
        rc, out, err = outs[i]
        if _failed(rc, out):
            # 0.25.0: perché la prima volta era fallita; altrimenti di una prova instabile non resta traccia
            motivo = [r.strip()[2:].strip() for r in out.splitlines() if r.strip().startswith("KO")][:3] or [f"codice {rc}: " + (err or "")[-300:].strip()]
            print(f"  riprovo da sola {' '.join((name, *args))}, la prima volta: " + " | ".join(motivo)[:900], flush=True)
            rc, out, err = _timed(runner, name, args)
            RETRIED.append((" ".join((name, *args)), not _failed(rc, out)))
            label += "  [fallita insieme alle altre, riprovata da sola: " + ("fallita di nuovo]" if _failed(rc, out)
                                                                             else "riuscita]")
        _report(name, label, rc, out, err)


if __name__ == "__main__":
    PARALLEL = parallel_from(sys.argv, os.environ)
    if "--indice" in sys.argv:  # solo l'indice per area, senza far girare le prove
        print("tests/INDICE.md", "aggiornato" if write_index() else "già aggiornato")
        sys.exit(0)
    write_index()
    print("Parser");  test_parsers()
    print("Macchina (simulatore)");  test_machine()
    print("Macchina con report di stato a metà riga (come la scheda ESP32 del B1)");  test_machine(glitch=True)
    print("Coordinate macchina negative");  test_negative_space()
    run_suite("test_gcode.py", "Generatore G-code (eseguito sul simulatore)")
    run_suite("test_controller.py", "Controller: verifica, errori, override, ripresa, fire")
    run_suite("test_editor_ui.py", "Editor: mouse e tastiera sulla tela")
    run_suite("test_v03.py", "Materiali, test materiale, vettorizzazione, testo variabile e curvo")
    run_suite("test_v04.py", "Progetti .lbrn2, galleria forme, comandi da Claude (MCP)")
    run_suite("test_v05.py", "Barra numerica, livelli in tabella, guida ?, riconoscimento macchina, anteprima")
    run_suite("test_v06.py", "Lingue: inglese, italiano, spagnolo, francese, portoghese, tedesco")
    run_suite("test_v07.py", "Interfaccia Banco: ricerca comandi, strati, percorso, menu radiale, cabina, Officina")
    run_suite("test_v08.py", "Ottimizza lo spazio (nesting) e modelli di laser pronti")
    run_suite("test_v09.py", "QR e codici a barre, testo su tracciato, rotativo, più pannelli e linee comuni")
    run_suite("test_v091.py", "Flusso completo sul simulatore: pannello Laser stabile, fine lavoro a testa ferma, piano pulito")
    run_suite("test_v10.py", "Foto veloci, Prepara foto, foto in linee e riempimento, prova foto")
    run_suite("test_v101.py", "Avvio robusto: errori visibili, istanza unica, scelta interfaccia, installatore")
    run_suite("test_v102.py", "Anteprima che non copre la foto, zoom a punti veri in Prepara foto")
    run_suite("test_v103.py", "Suggerimenti pronti, nesting nella barra, piano più reattivo e identico")
    run_suite("test_v104.py", "Rapporto per l'assistenza, registro della comunicazione, installatore")
    run_suite("test_v104_verifica.py", "Verifica: allarme dei limiti software, Stop/reset/Disconnetti, corsa letta dalla scheda")
    run_suite("test_v104_aggiorna.py", "Aggiornamento dal programma: Release di GitHub, SHA-256, installatore /AGGIORNA")
    run_suite("test_v105.py", "Correzione della scansione avanti e indietro, prova da incidere, Acmer S1")
    run_suite("test_v106.py", "Aspetto: tema scuro, chiaro o come Windows, colore principale")
    run_suite("test_v107.py", "Telecamera: la scelta si ricorda, «Nessuna» non accende la webcam")
    run_suite("test_v108.py", "Progetti .lbrn2: foto non più specchiate, testi al loro posto")
    run_suite("test_v110.py", "Guardia fiamme, taratura da foto del test, controllo dal telefono")
    run_suite("test_v111.py", "Fiamma con il cuore bianco, nomi sotto i comandi")
    run_suite("test_v120.py", "Laser in Wi-Fi, copie delle impostazioni della scheda, 39 modelli pronti")
    run_suite("test_v121.py", "Scheda rimasta in prova, verifica senza risposte, schede senza G55")
    run_suite("test_v122.py", "Assi invertibili, velocità in mm/s, MKS DLC32")
    run_suite("test_v123.py", "Anteprima che segue il punto di riferimento, puntino fino al 20%")
    run_suite("test_v124.py", "Porta la testa sul punto scelto del disegno")
    run_suite("test_v125.py", "Foto dei progetti .lbrn2 uguali in «Prepara foto», maniglie incomplete")
    run_suite("test_v130.py", "Segni del piano spiegati, modalità esperto, configurazione guidata della macchina")
    run_suite("test_v132.py", "Foto e disegni su livelli separati, formati delle immagini")
    run_suite("test_v133.py", "Effetti per le foto (matita, china, linee, puntinismo…)")
    run_suite("test_v134.py", "Profili macchina da condividere, YouTube, 8 modelli nuovi verificati")
    run_suite("test_v135.py", "Ritratto a matita, partenza delle immagini, retino spiegato, Longer Ray5 10W e 20W")
    run_suite("test_v136.py", "Puzzle da foto, installatore che chiude il collegamento con Claude")
    run_suite("test_v140.py", "Schizzo del soggetto (sfondo tolto), Scultura 3D da modello a strati e a incastro")
    run_suite("test_v141.py", "Anteprima 3D con la scheda grafica, con l'anteprima semplice di riserva")
    run_suite("test_v142.py", "Scultura 3D: niente blocchi con i modelli scomodi, avvisi, Annulla, sistemazione veloce")
    run_suite("test_v150.py", "Piani di lavoro: più lavori in un progetto, si prepara il prossimo mentre il laser incide")
    run_suite("test_v150.py", "Piani di lavoro nell'interfaccia Banco", "banco")
    run_suite("test_v160.py", "Materiali imparati: la curva del tuo legno dalle foto dei test, toni e anteprima")
    run_suite("test_v160.py", "Materiali imparati nell'interfaccia Banco", "banco")
    run_suite("test_v161.py", "Velocità della porta seriale a mano, avviso se la scheda non risponde")
    run_suite("test_v161.py", "Velocità della porta seriale nell'interfaccia Banco", "banco")
    run_suite("test_v162.py", "Homing interrotto da un allarme non valido, messaggio dell'allarme, codice QR davanti")
    run_suite("test_v162.py", "Homing interrotto e codice QR nell'interfaccia Banco", "banco")
    run_suite("test_v163.py", "Scheda muta dopo la connessione: reset morbido automatico, una volta sola")
    run_suite("test_v170.py", "Schizzo del soggetto: tratto a matita nuovo, aiuti (riquadro, tieni, togli)")
    run_suite("test_v170.py", "Schizzo del soggetto nell'interfaccia Banco", "banco")
    run_suite("test_v172.py", "Area di lavoro non credibile, foto troppo fitte per la porta, override, Mecpow X3S")
    run_suite("test_v172.py", "Area non credibile, foto fitte e override nell'interfaccia Banco", "banco")
    run_suite("test_v173.py", "ESP32 muto dopo la connessione: riavvio dalle linee DTR/RTS; strumento Misura leggibile")
    run_suite("test_v173.py", "Riavvio dalle linee DTR/RTS e strumento Misura nell'interfaccia Banco", "banco")
    run_suite("test_v175.py", "Calibrazione della camera con i punti messi a mano sui dischi incisi")
    run_suite("test_v175.py", "Punti a mano della camera nell'interfaccia Banco", "banco")
    run_suite("test_v176.py", "Pennelli precisi dello Schizzo del soggetto, velo rosso; il simulatore non tocca il profilo")
    run_suite("test_v176.py", "Pennelli precisi e simulatore nell'interfaccia Banco", "banco")
    run_suite("test_v177.py", "Invia un rapporto all'assistenza: rapporto più completo, consenso, invio ed email")
    run_suite("test_v177.py", "Rapporto all'assistenza nell'interfaccia Banco", "banco")
    run_suite("test_v178.py", "Ricevitore dei rapporti attivo: pulsante Invia")
    run_suite("test_v1711.py", "Aggiornamento dal programma: errori visibili e nuovi tentativi")
    run_suite("test_v1711.py", "Aggiornamento dal programma nell'interfaccia Banco", "banco")
    run_suite("test_v1712.py", "Pennello veloce, zoom sull'originale e autofocus con sonda")
    run_suite("test_v1712.py", "Pennello, zoom e autofocus nell'interfaccia Banco", "banco")
    run_suite("test_v1713.py", "Raccordo su un angolo solo (rettangolo e strumento Nodi)")
    run_suite("test_v1713.py", "Raccordo su un angolo solo nell'interfaccia Banco", "banco")
    run_suite("test_v1714.py", "Acmer P3 nel catalogo e profili dei produttori (.lbdev)")
    run_suite("test_v1716.py", "Rilievo 3D su tavola (in prova) e forbici")
    run_suite("test_v1716.py", "Rilievo 3D e forbici nell'interfaccia Banco", "banco")
    run_suite("test_v1717.py", "Forbici: pezzi agganciati in una forma sola; Unisci estremi corretto")
    run_suite("test_sculpfun_c1.py", "Sculpfun C1 3W e 6W nel catalogo")
    run_suite("test_v180.py", "Versione per Linux: AppImage, aggiornamento, porta USB, menu, avviso sul collaudo")
    run_suite("test_v180.py", "Versione per Linux nell'interfaccia Banco", "banco")
    run_suite("test_v181_camera.py", "Telecamera del Falcon A1 (USB, mai nera) e telecamere di rete")
    run_suite("test_v181_camera.py", "Telecamere del Falcon A1 nell'interfaccia Banco", "banco")
    run_suite("test_v181_sonda.py", "Autofocus: segnale della sonda al contrario ($6)")
    run_suite("test_v181_sonda.py", "Autofocus: sonda al contrario nell'interfaccia Banco", "banco")
    run_suite("test_v181_anteprima.py", "Anteprima del Riempimento per livello intero, come il G-code")
    run_suite("test_v181_anteprima.py", "Anteprima del Riempimento nell'interfaccia Banco", "banco")
    run_suite("test_v182_raggio.py", "Raggio degli angoli nella barra in alto; raggio anche per poligoni e stelle")
    run_suite("test_v182_raggio.py", "Raggio degli angoli nella barra del Banco", "banco")
    run_suite("test_v183_selezione.py", "Selezione: un clic sceglie un oggetto solo; nesting senza selezione finale")
    run_suite("test_v183_selezione.py", "Selezione e nesting nell'interfaccia Banco", "banco")
    run_suite("test_v183_gerber.py", "Circuiti stampati: importazione dei file Gerber e dei fori Excellon")
    run_suite("test_v183_gerber.py", "Circuiti stampati (Gerber) nell'interfaccia Banco", "banco")
    run_suite("test_v184_risposte.py", "Risposte perse alla fine di verifica e lavoro (Creality Falcon A1)")
    run_suite("test_v185_stampa_taglia.py", "Stampa e taglia (in prova): crocette, PDF in misure vere, allineamento al foglio")
    run_suite("test_v185_stampa_taglia.py", "Stampa e taglia nell'interfaccia Banco", "banco")
    run_suite("test_v185_aria.py", "Comando dell'air assist a scelta: M8, M7 o nessuno")
    run_suite("test_v185_aria.py", "Comando dell'air assist nell'interfaccia Banco", "banco")
    run_suite("test_v186_menu.py", "Menu del tasto destro sul piano (interfaccia classica)")
    run_suite("test_v186_menu.py", "Tasto destro nel Banco: resta il menu radiale", "banco")
    run_suite("test_v187_lucciola.py", "Lucciola: laser acceso al minimo, potenza limitata, spegnimento da solo")
    run_suite("test_v187_lucciola.py", "Lucciola nell'interfaccia Banco", "banco")
    run_suite("test_v188_chiusure.py", "Chiusura improvvisa dopo l'invio di un rapporto; traccia quando la finestra si pianta")
    run_suite("test_v188_chiusure.py", "Chiusure improvvise e blocchi nell'interfaccia Banco", "banco")
    run_suite("test_v189_uscita.py", "Finestra chiusa = programma chiuso: timer e chiusura garantita")
    run_suite("test_v1811_aggancio.py", "Aggancio mentre si sposta: angoli, mezzerie, centri e nodi dell'oggetto, non il punto del mouse")
    run_suite("test_v1811_aggancio.py", "Aggancio mentre si sposta nell'interfaccia Banco", "banco")
    run_suite("test_v1812_ray5_40w.py", "Longer Ray5 40W nel catalogo")
    run_suite("test_v1812_pacchetti.py", "Costruzione su GitHub: lo specchio dei pacchetti che non risponde non ferma più la Release")
    run_suite("test_v1814_makerhub.py", "MakerHub (in prova): i quattro strumenti nel menu e il disegno che arriva dal loro sito")
    run_suite("test_v1814_makerhub.py", "MakerHub nell'interfaccia Banco", "banco")
    run_suite("test_v1815_g55.py", "Scheda che rifiuta G55 con un altro errore e poi tace (OMTech K40)")
    run_suite("test_v1815_g55.py", "Scheda che rifiuta G55 nell'interfaccia Banco", "banco")
    run_suite("test_v1816_swift.py", "Atomstack Swift 7W e 12W nel catalogo; 460800 baud fra le velocità provate")
    run_suite("test_v1816_cnc3018.py", "CNC 3018 con il laser al posto del mandrino (Genmitsu 3018-PRO) nel catalogo")
    run_suite("test_v1816_prove.py", "Prove su GitHub: una volta sola per versione, quattro suite insieme, secondo tentativo da sole")
    run_suite("test_v1816_avvio.py", "Guardia d'avvio: gli errori prima della finestra vengono scritti e mostrati, anche senza Qt")
    run_suite("test_v1816_nesting_manuale.py", "Nesting manuale: area disegnata sul piano, laser sui punti, T1 mai inciso")
    run_suite("test_v1816_nesting_manuale.py", "Nesting manuale nell'interfaccia Banco", "banco")
    run_suite("test_v1817_nesting_manuale.py", "Nesting manuale: solo i pezzi selezionati, forme sotto ignorate, contorno che sparisce")
    run_suite("test_v1817_nesting_manuale.py", "Nesting manuale (correzioni) nell'interfaccia Banco", "banco")
    run_suite("test_v1817_wifi.py", "Collegamento Wi-Fi del laser: procedura guidata, famiglie di schede, privacy della password")
    run_suite("test_v1817_wifi.py", "Collegamento Wi-Fi del laser nell'interfaccia Banco", "banco")
    run_suite("test_v190_interfaccia.py", "Doppio clic = strumento bloccato; scritte delle linguette dei piani")
    run_suite("test_v190_interfaccia.py", "Strumento bloccato e linguette nell'interfaccia Banco", "banco")
    run_suite("test_v190_cpu.py", "Processori vecchi: istruzioni lette all'avvio e librerie compatibili")
    run_suite("test_v190_nesting_finestra.py", "Nesting manuale in una finestra sola, homing dalla spunta del laser")
    run_suite("test_v190_nesting_finestra.py", "Nesting manuale in una finestra sola nell'interfaccia Banco", "banco")
    run_suite("test_v190_mezzetinte.py", "Mezzetinte: dimensione del punto e misure collegate")
    run_suite("test_v190_telecamera.py", "Telecamera senza calibrazione e foto del piano dal telefono")
    run_suite("test_v190_telecamera.py", "Telecamera senza calibrazione e foto dal telefono nell'interfaccia Banco", "banco")
    run_suite("test_v190_wifi_registro.py", "Wi-Fi guidato: il registro viene salvato a fine procedura")
    run_suite("test_v191_wifi.py", "Wi-Fi sul vero: telecamere lontane dalla porta del laser, scheda con «$wifi»")
    run_suite("test_v191_wifi.py", "Wi-Fi sul vero nell'interfaccia Banco", "banco")
    run_suite("test_v192_wifi.py", "Wi-Fi delle Longer: interruttore «$50», messaggi e attesa della scheda vera")
    run_suite("test_v192_wifi.py", "Wi-Fi delle Longer nell'interfaccia Banco", "banco")
    run_suite("test_v192_g55.py", "Scheda che su G55 tace o risponde con un errore, in verifica e nel lavoro: lavoro fermato e rifatto senza")
    run_suite("test_v192_g55.py", "Scheda senza G55 nell'interfaccia Banco", "banco")
    run_suite("test_v192_strumenti.py", "Barra degli strumenti: pulsante Strumenti e comando unico per MakerHub")
    run_suite("test_v192_strumenti.py", "Menu Strumenti e comando unico per MakerHub nell'interfaccia Banco", "banco")
    run_suite("test_v192_acmer_p2.py", "Acmer P2 da 10, 20 e 33 W nel catalogo dei modelli: dati ufficiali, riconoscimento della scheda")
    run_suite("test_v192_analisi.py", "Scorciatoie valide, ordine dei tagli, preparazione del lavoro con Annulla, materiali per potenza, Preferenze, ricerca comandi, anteprime")
    run_suite("test_v192_analisi.py", "Banco sugli schermi piccoli, avvio fermo al suo posto, barra della selezione, ricerca e Preferenze", "banco")
    run_suite("test_v192_analisi.py", "Tema chiaro: testi leggibili sulle righe selezionate", "chiaro")
    run_suite("test_v193_piano.py", "Piano mostrato ruotato di 90°, angolo dell'homing: «casa» a fine lavoro, angolo scelto nella configurazione guidata, file in coordinate macchina")
    run_suite("test_v193_piano.py", "Piano ruotato e angolo dell'homing nell'interfaccia Banco", "banco")
    run_suite("test_v193_avvio.py", "Avvio robusto: Windows troppo vecchio detto chiaro, icona giusta sulla barra di Windows")
    run_suite("test_v193_cerca.py", "Ricerca comandi: casella «Cerca un comando» nella barra in basso della classica")
    run_suite("test_v193_cerca.py", "Ricerca comandi nell'interfaccia Banco: resta la finestrella", "banco")
    run_suite("test_v194_sculpfun_e1.py", "Sculpfun E1 nel catalogo: 12 W, Pro 21 W e modulo infrarosso, riconoscimento dall'area di lavoro")
    run_suite("test_v195_nodi.py", "Strumento Nodi: più nodi selezionati insieme, nodi di più forme, unione di due nodi (J fonde, Maiusc+J collega)")
    run_suite("test_v195_nodi.py", "Strumento Nodi con più nodi e unione nell'interfaccia Banco", "banco")
    run_suite("test_v195_movimento.py", "Scheda Movimento: Puntino e Lucciola al centro delle frecce, joystick virtuale sul simulatore")
    run_suite("test_v195_movimento.py", "Puntino, Lucciola e joystick nell'interfaccia Banco", "banco")
    run_suite("test_v195_varie.py", "Nesting manuale che sporge dai pannelli, elenco delle scorciatoie, Sculpfun E1 dalla scheda e tabella Sculpfun, Riconosci → Applica che tiene angolo e assi")
    run_suite("test_v195_varie.py", "Nesting manuale e scorciatoie nell'interfaccia Banco", "banco")
    run_suite("test_v196_tracciati.py", "Tracciati puliti: Semplifica tracciati con lo scarto misurato, disegno a mano libera, Allinea e Distribuisci sui nodi")
    run_suite("test_v196_tracciati.py", "Semplifica tracciati, mano libera e nodi nell'interfaccia Banco", "banco")
    run_suite("test_v196_varie.py", "DXF con valori vuoti, freccette nei campi della barra, vista di ogni piano, G-code CRLF")
    run_suite("test_v196_varie.py", "Freccette nei campi, vista dei piani e CRLF nell'interfaccia Banco", "banco")
    run_suite("test_v200_camera_testa.py", "Camera della testa: calibrazione col puntino inciso, laser e camera dove vuoi, origine dalla camera, tavola da due angoli, foto del piano a mosaico, telecamere cercate di nuovo")
    run_suite("test_v200_camera_testa.py", "Camera della testa nell'interfaccia Banco", "banco")
    run_suite("test_v200_selezione.py", "Selezione più visibile: linea piena con alone del colore d'accento")
    run_suite("test_v200_selezione.py", "Selezione più visibile nell'interfaccia Banco", "banco")
    run_suite("test_v200_nomi.py", "Nome del progetto dal file importato e file di provenienza delle forme")
    run_suite("test_v200_nomi.py", "Nome del progetto e file di provenienza nell'interfaccia Banco", "banco")
    run_suite("test_v201_aria.py", "Air assist delle schede MKS DLC32 (M7) e scelta dell'aria che resta rifacendo il profilo")
    run_suite("test_v201_aria.py", "Air assist delle MKS DLC32 nell'interfaccia Banco", "banco")
    run_suite("test_v202_barra.py", "Barra in basso: «File: …» leggibile, posizione e velocità vuote senza spazio, laser collegato senza allargare")
    run_suite("test_v202_barra.py", "Barra in basso leggibile nell'interfaccia Banco", "banco")
    run_suite("test_v203_soggetto.py", "Schizzo del soggetto: ricerca automatica che si spegne, il soggetto parte vuoto e resta solo quello dipinto con Tieni")
    run_suite("test_v203_soggetto.py", "Schizzo del soggetto che parte da vuoto nell'interfaccia Banco", "banco")
    run_suite("test_v203_ritaglio.py", "Foto ritagliata a forma: cuore, stella, nuvola, cerchio ed esagono in Prepara foto, ritaglio con una forma del disegno, foto ruotata in negativo che non incide fuori")
    run_suite("test_v203_ritaglio.py", "Foto ritagliata a forma nell'interfaccia Banco", "banco")
    run_suite("test_v203_testo.py", "Testo: anteprima del carattere sul testo vero scorrendo l'elenco, spaziatura delle lettere senza salti e delle righe")
    run_suite("test_v203_testo.py", "Testo: anteprima del carattere e spaziature nell'interfaccia Banco", "banco")
    run_suite("test_v203_misure.py", "Barra delle misure: caselle X, Y, L, A, R e rotazione larghe quanto serve al numero (la prima cifra non esce più tagliata)")
    run_suite("test_v203_misure.py", "Barra delle misure nell'interfaccia Banco: numeri interi senza allargare la barra", "banco")
    run_suite("test_v203_telecamere.py", "Telecamera della testa e del piano: si scelgono sempre (quella già usata passa di qua), «Calibra» sempre possibile, calibrazione nuova mai scartata senza chiedere")
    run_suite("test_v203_telecamere.py", "Scelta delle telecamere e calibrazione sempre possibile nell'interfaccia Banco", "banco")
    run_suite("test_v204_piano_veloce.py", "Editor veloce con i disegni complessi: forme e selezione disegnate una volta sola e non a ogni movimento del mouse, clic sui gruppi, tracciati letti in blocco")
    run_suite("test_v204_piano_veloce.py", "Editor veloce con i disegni complessi nell'interfaccia Banco", "banco")
    run_suite("test_v204_piano_veloce.py", "Editor veloce con i disegni complessi su uno schermo al 125%", "scala125")
    run_suite("test_v205_scatti_wifi.py", "PC lenti: misure della selezione, istantanee per Annulla e punti dell'aggancio senza fermare la finestra, scatti dei trascinamenti nel rapporto; Wi-Fi delle Makerbase: «Il laser non trova la rete»")
    run_suite("test_v205_scatti_wifi.py", "PC lenti e Wi-Fi delle Makerbase nell'interfaccia Banco", "banco")
    run_suite("test_v205_richieste.py", "Angoli del rettangolo raccordati verso l'interno, riga dei Livelli che segue il livello assegnato, anteprima dell'offset sul piano, opzioni dello strumento Forme subito; finestra della camera della testa ridimensionabile, pulsante dello sfondo del piano; Linux: libgthread nell'AppImage e libreria mancante detta all'avvio; ringraziamenti sulla schermata di avvio, in Aiuto e nel rapporto")
    run_suite("test_v205_richieste.py", "Angoli verso l'interno, Livelli, offset, Forme, camera della testa, sfondo del piano e ringraziamenti nell'interfaccia Banco", "banco")
    run_suite("test_v206_richieste.py", "Foto ritagliata con una forma: misure, maniglie, Allinea e aggancio del lavoro sulla sola parte che si vede, Contorno da tagliare; Prepara foto: forma sull'originale e riquadro del ritaglio che si sposta e si allarga; ingranaggio a evolvente con modulo, angolo di pressione, gioco, foro e alleggerimenti; precisazione dei ringraziamenti")
    run_suite("test_v206_richieste.py", "Foto ritagliata, Contorno da tagliare, Prepara foto, ingranaggio e ringraziamenti nell'interfaccia Banco", "banco")
    run_suite("test_v206_rapporti.py", "Rapporti del 18/11: punto di riferimento che resta dopo il riavvio, scritte del test materiali con potenza e velocità scelte e numeri arrotondati, invio prudente in Wi-Fi, schede che interrompono le risposte lunghe, lente molto grandangolare della camera della testa, tasto destro su una foto")
    run_suite("test_v206_rapporti.py", "Rapporti del 18/11 nell'interfaccia Banco", "banco")
    run_suite("test_v207_svg_grigi.py", "SVG con contorno e riempimento separati da soli; riempimenti in toni di grigio con la potenza dal grigio di ogni forma (nero = massima, bianco = non si incide), forme sopra che coprono quelle sotto, fori vuoti; loghi neri, colori e file di prima come prima; anteprima dei toni; salvataggio; traduzioni")
    run_suite("test_v207_svg_grigi.py", "SVG con riempimenti grigi nell'interfaccia Banco", "banco")
    run_suite("test_v207_svg_vuoti.py", "SVG con tracciati senza disegno (<path/> senza «d», come nei file di xTool Creative Space): il resto del file si importa; SVG sani byte per byte identici; attributi con «>» o apostrofi non rovinati; da file e .svgz; rettangoli e cerchi con trasformazioni speculari al posto giusto")
    run_suite("test_v238_sfumature_svg.py", "Riempimenti sfumati degli SVG (Evoluzione2): una figura con la sfumatura lineare o radiale diventa una foto ritagliata sulla sua forma, in Scala di grigi; G-code confrontato punto per punto con lo stesso file disegnato da un altro programma; trasformazioni, tappe, trasparenze; chi sta sopra copre; livello con velocità e potenze dei riempimenti; file rovinati; guasti messi apposta")
    run_suite("test_v238_sfumature_svg.py", "Riempimenti sfumati degli SVG, nell'interfaccia Banco", "banco")
    run_suite("test_v207_scia.py", "Scia dell'incisione sul piano: si spegne dal menu Visualizza (ricordato), ridisegno al massimo 4 volte al secondo, nascosta con l'anteprima del lavoro guardando un altro piano senza gli altri piani")
    run_suite("test_v207_scia.py", "Scia dell'incisione nell'interfaccia Banco", "banco")
    run_suite("test_v207_piano.py", "G-code «del piano» di un programma esterno adattato al laser del profilo (watt, velocità massima, assi, G55, fuori dal piano), solo con le funzioni in prova; il collegamento diretto con la M2 non c'è")
    run_suite("test_v207_piano.py", "G-code «del piano» nell'interfaccia Banco", "banco")
    run_suite("test_v206_cook.py", "Free Laser Cook (in prova): conto dell'energia e delle passate, G-code a testa alzata con pausa per girare, righe della griglia, firma e giro dell'aroma sul legno; ricette incluse, salvate, esportate e importate; finestra dietro il codice con le accortezze da spuntare")
    run_suite("test_v206_cook.py", "Free Laser Cook nell'interfaccia Banco", "banco")
    run_suite("test_v207_barra.py", "Barra in alto personalizzabile: i comandi che usi di più dopo quelli di sempre, nell'ordine scelto, ricordati; finestra con Cerca, Aggiungi, Togli, Su, Giù, Svuota; tasto destro sulle barre")
    run_suite("test_v207_barra.py", "Barra personalizzabile: nel Banco la voce non c'è", "banco")
    run_suite("test_v208_mac.py", "Versione per macOS (anteprima): pacchetto con permessi di camera e rete locale, avvio isolato, numba solo su Apple Silicon, permesso della camera chiesto dal filo della finestra, avviso di errore all'avvio")
    run_suite("test_v209_laser.py", "Più laser configurati, ognuno con il suo nome: tendina nel pannello Laser, nome, laser nuovo da un modello o copia, tolto dall'elenco, porta ricordata per ogni laser, profilo e piano che cambiano")
    run_suite("test_v209_laser.py", "Più laser e tendina dei laser nell'interfaccia Banco", "banco")
    run_suite("test_v209_disegno.py", "Guide dai righelli (aggancio, salvate nel progetto, piano ruotato), deformazione a 4 punti (prospettiva) e a 16 punti (griglia), larghezza delle fessure degli incastri")
    run_suite("test_v209_disegno.py", "Guide, deformazione e fessure nell'interfaccia Banco", "banco")
    run_suite("test_v209_rapporti.py", "Rapporti del 19/11: Wi-Fi con WPA2/WPA3 insieme e router recenti, rete propria del laser; porte CH341 su Linux e porta scritta a mano; camera della testa ferma senza homing; Prepara foto con una forma che ritaglia la foto come dalla pagina principale")
    run_suite("test_v209_rapporti.py", "Wi-Fi dei router recenti, porte a mano e homing della camera della testa nell'interfaccia Banco", "banco")
    run_suite("test_v210_tastiera.py", "La testa con la tastiera: Alt+Maiusc+frecce, passi Alt+1…5, Z, origine, anche con oggetti selezionati e in Stampa e taglia (Ctrl+1, Ctrl+2); niente durante il lavoro; tasti tutti diversi")
    run_suite("test_v210_tastiera.py", "La testa con la tastiera nell'interfaccia Banco", "banco")
    run_suite("test_v210_disegno.py", "Linea tratteggiata, Ritaglia con la forma e al piano, rampa dei riempimenti (timbri), Z che scende a ogni passata, Separa sui tracciati con più figure e Scomponi sui gruppi")
    run_suite("test_v210_disegno.py", "Tratteggio, ritaglio, rampa, Z per passata, Separa e Scomponi nell'interfaccia Banco", "banco")
    run_suite("test_v210_ripresa.py", "Lavoro in corso salvato sul disco e ripreso dopo la riapertura del programma, Scarta, file rovinati; Parti da qui nell'anteprima")
    run_suite("test_v210_ripresa.py", "Ripresa dal disco e Parti da qui nell'interfaccia Banco", "banco")
    run_suite("test_v211_joystick.py", "Joystick pronto e fedele: pezzetti al ritmo del tempo vero, la testa gira subito anche con code da 15, 63 e 127 posti, velocità vera, bordo, rilascio, simulatore con i jog in coda come le schede vere")
    run_suite("test_v211_joystick.py", "Joystick pronto e fedele nell'interfaccia Banco", "banco")
    run_suite("test_v211_falcon.py", "Angolo dello 0 e assi che non si contraddicono più (Falcon A1 del rapporto 2E95): avviso con correzione, configurazione guidata, catalogo, prova delle frecce dall'angolo dell'homing, simulatore; freccia «Continuo» mai muta al bordo")
    run_suite("test_v211_falcon.py", "Angolo dello 0, assi e freccia «Continuo» nell'interfaccia Banco", "banco")
    run_suite("test_v211_grigio.py", "Grigio delle forme scelto nel pannello Proprietà: riga Grigio, tono e potenza, più forme insieme, gruppi, Annulla, G-code e salvataggio")
    run_suite("test_v211_grigio.py", "Grigio delle forme nell'interfaccia Banco", "banco")
    run_suite("test_v211_foto.py", "Prepara foto anche sulla foto ritagliata con una forma: menu in alto, tasto destro e pannello Proprietà")
    run_suite("test_v211_foto.py", "Prepara foto sulla foto ritagliata nell'interfaccia Banco", "banco")
    run_suite("test_v212_moduli.py", "Moduli aggiuntivi: cartella dei dati, modulo.json, versione adatta, errori che restano del modulo (importazione, registrazione, comando), niente comandi a metà né al posto di quelli del programma, traduzioni, riga nel rapporto, spenti nello Store; nessun comando né file per macchine non GRBL nel programma")
    run_suite("test_v212_moduli.py", "Moduli aggiuntivi nell'interfaccia Banco", "banco")
    run_suite("test_v212_lucciola.py", "Finestre chiuse che restavano attaccate ai segnali (rapporti 75E8 e ABFC): Lucciola dopo Stampa e taglia, copie della scheda dopo un cambio di collegamento, nessuna lambda sui segnali di controllore, scheda Laser e finestra principale")
    run_suite("test_v212_lucciola.py", "Finestre chiuse attaccate ai segnali nell'interfaccia Banco", "banco")
    run_suite("test_v212_lucciola_tasto.py", "Lucciola dalla tastiera (Alt+Maiusc+L): come il pulsante, tetto di potenza, niente raggio senza macchina, in lavoro o in allarme, Stop che la spegne davvero anche nel programma, con Stampa e taglia davanti")
    run_suite("test_v212_lucciola_tasto.py", "Lucciola dalla tastiera nell'interfaccia Banco", "banco")
    run_suite("test_v212_velocita.py", "Velocità costante a laser spento (riempimenti e immagini) e «Spostamenti a vuoto più lenti» (macchina): righe intere a velocità di lavoro senza G0, salti fra le forme e fra i livelli che restano, G-code identico alla 0.21.1 con le caselle spente, tetto alla velocità della scheda, Contorno, stima del tempo, file vecchi")
    run_suite("test_v212_velocita.py", "Velocità costante e spostamenti a vuoto nell'interfaccia Banco", "banco")
    run_suite("test_v212_joystick_fisico.py", "Joystick fisico (G13, pad, joystick USB) con un controller finto: zona morta e taratura del centro, si arma solo dal centro, programma in secondo piano e finestre aperte, guardiano e scollegamento, homing obbligatorio, tetto della «Velocità jog» e mai oltre 6000, nessun comando del laser, lavoro e allarme, un solo padrone fra schermo, tastiera e levetta, verso, pressione lunga per Homing e X0 Y0, controller ricordato, da riaccendere a ogni avvio, libreria che manca")
    run_suite("test_v212_joystick_fisico.py", "Joystick fisico nell'interfaccia Banco", "banco")
    run_suite("test_v212_continuo.py", "«Continuo» e joystick quando il piano del profilo è più grande della corsa della scheda (rapporto 3802): bordo vero con coordinate positive e negative, assi invertiti e piano ruotato, nessun error:15, rifiuto spiegato sotto le frecce con «Usa le misure della macchina», avviso al collegamento, simulatore con la corsa del profilo")
    run_suite("test_v212_continuo.py", "«Continuo» e joystick al bordo vero nell'interfaccia Banco", "banco")
    run_suite("test_v212_calibrazione.py", "Calibrazione della camera con la scheda che si riavvia da sola (rapporti E933 e 44A1): riavvii chiesti e no, homing tolto, la calibrazione si ferma con il messaggio e senza altri movimenti, inizio e fine nel registro, passaggio al cartone spiegato")
    run_suite("test_v212_primo_avvio.py", "Primo avvio (rapporto E698, Mac M1): finestra della scelta distrutta prima della finestra principale, pulizia della memoria sospesa durante la costruzione e riattivata anche se fallisce, porte del sistema del Mac in fondo e segnate")
    run_suite("test_v212_primo_avvio.py", "Primo avvio nell'interfaccia Banco", "banco")
    run_suite("test_v212_catalogo.py", "Catalogo: VEVOR A7 5W (come l'Atomstack A5 Pro) e Sculpfun iCube Ultra Dual 12W e 1.2W IR (area prudente 135 × 135, dichiarata 150 × 135, famiglia nel riconoscimento, nota sul raggio a 1064 nm, accelerazione 500, tabella dei materiali Sculpfun con interlinea 0,05), traduzioni")
    run_suite("test_v201_finestra.py", "La finestra non si allarga mai oltre lo schermo (scritta «File:» della barra in basso), in tutte le lingue")
    run_suite("test_v201_finestra.py", "Finestra che resta nello schermo nell'interfaccia Banco", "banco")
    run_suite("test_v201_nomi.py", "Il nome del progetto dato dall'importazione segue i file che restano sul piano")
    run_suite("test_v201_nomi.py", "Nome del progetto che segue i file nell'interfaccia Banco", "banco")
    run_suite("test_v201_lentezza.py", "Telecamera USB a riposo quando nessuno la guarda, rallentamenti nel registro e nel rapporto")
    run_suite("test_v201_carverall_jl9.py", "Carverall JL9 (X1 Pro) 20W nel catalogo: dati ufficiali, riconoscimento dall'area di lavoro")
    run_suite("test_v202_camera_testa.py", "Calibrazione completa della camera della testa (griglia incisa, lente, inclinazione, verifica onesta), mosaico preciso, camera del piano aiutata, vista raddrizzata e zoom, crocetta dal centro camera")
    run_suite("test_v202_camera_testa.py", "Calibrazione completa e vista della testa nell'interfaccia Banco", "banco")
    run_suite("test_v202_pausa.py", "Pausa prima di un livello: G-code con M0, invio diretto che si ferma e riprende, Annulla durante la pausa")
    run_suite("test_v202_pausa.py", "Pausa prima di un livello nell'interfaccia Banco", "banco")
    run_suite("test_v202_linee_piatte.py", "Linee orizzontali, verticali e punti dentro la selezione col rettangolo e negli ingombri")
    run_suite("test_v202_linee_piatte.py", "Linee piatte nella selezione nell'interfaccia Banco", "banco")
    run_suite("test_v220_galleria.py", "Galleria dei lavori condivisi (in prova): comandi nel menu File, modulo, progetto ripulito e che cosa parte davvero, foto senza EXIF, risposte e file ostili, voti, segnalazioni, «I miei lavori», apertura come progetto nuovo")
    run_suite("test_v220_galleria.py", "Galleria dei lavori condivisi nell'interfaccia Banco", "banco")
    run_suite("test_v220_aria.py", "Configurazione guidata della macchina, passo dell'aria: due prove a laser spento (M8 e M7), aria che si spegne sempre, casi in cui la prova non si fa, scelta salvata nel profilo")
    run_suite("test_v220_aria.py", "Configurazione guidata della macchina, passo dell'aria nell'interfaccia Banco", "banco")
    run_suite("test_v220_incastri.py", "Adatta gli incastri allo spessore: spessore trovato da solo, fessure e fori allargati al centro, tacche più profonde, linguette più lunghe, bordi a dita con le punte ferme, angoli e tetti obliqui, incastri troppo vicini lasciati come sono, andata e ritorno")
    run_suite("test_v220_incastri.py", "Adatta gli incastri allo spessore nell'interfaccia Banco", "banco")
    run_suite("test_v2311_incastri_bocca.py", "Bocca delle fessure cambiando lo spessore (Schivo): con la parete spezzata, il petalo tondo che parte con un arco fitto, un dentino o uno smusso, la fessura è larga quanto la misura nuova fino all'imbocco (prima restava stretta, o la fessura veniva saltata); anche in «Cambia la larghezza delle fessure»; stringendo l'imbocco resta aperto; pezzi semplici uguali a prima; finestra e Annulla; guasti messi apposta")
    run_suite("test_v2311_incastri_bocca.py", "Bocca delle fessure cambiando lo spessore, nell'interfaccia Banco", "banco")
    run_suite("test_v221_vuoti.py", "Vuoti nelle righe di foto e riempimenti: salto veloce solo se resta lungo dopo le rincorse, mai all'indietro (foto con l'effetto Matita)")
    run_suite("test_v221_vuoti.py", "Vuoti nelle righe di foto e riempimenti nell'interfaccia Banco", "banco")
    run_suite("test_v221_import.py", "DXF con i colori numerati e del layer (il taglio rosso non si perde); SVG senza unità a 72, 90 o 96 dpi (Illustrator)")
    run_suite("test_v221_import.py", "DXF e SVG importati nell'interfaccia Banco", "banco")
    run_suite("test_v222_contorno.py", "Contorno con la partenza dalla posizione della testa: finito il giro la testa torna da dove è partita e il lavoro non si sposta (9 pallini, laser spento e puntino, rettangolo e convesso)")
    run_suite("test_v222_contorno.py", "Contorno con la partenza dalla testa nell'interfaccia Banco", "banco")
    run_suite("test_v222_banco_rete.py", "Rete di sicurezza del Banco: dopo un avvio fallito si parte in Classica con la fascia, alla seconda la scelta diventa Classica; Officina sul secondo monitor spenta sul Mac; prova d'avvio di GitHub anche nel Banco")
    run_suite("test_v223_studio.py", "Studia la macchina (in prova): prove guidate su K40 (scheda M2 Nano) e Ruida con schede finte, in qualsiasi ordine; il laser non si accende mai (comandi permessi, chiavi sbagliate innocue), diario e rapporto, indirizzo nascosto, difetti rimessi apposta")
    run_suite("test_v223_studio.py", "Studia la macchina nell'interfaccia Banco", "banco")
    run_suite("test_v223_png_trasparenti.py", "Immagini con lo sfondo trasparente: sulla tela si vede solo la parte piena, il clic sul trasparente prende quello che c'è sotto, il trasparente non si incide mai (negativo, luminosità, contrasto); stesso G-code di prima senza trasparenza")
    run_suite("test_v223_png_trasparenti.py", "Immagini con lo sfondo trasparente nell'interfaccia Banco", "banco")
    run_suite("test_v224_caratteri.py", "Grandezza dei caratteri dell'interfaccia: stessi pixel sugli schermi a 72 punti per pollice (Mac), scelta in Impostazioni e nelle Preferenze (85–150%), ogni foglio di stile e ogni carattere passa dallo stesso punto")
    run_suite("test_v224_caratteri.py", "Grandezza dei caratteri nell'interfaccia Banco", "banco")
    run_suite("test_v224_atomstack.py", "Atomstack X30 Pro / S30 Pro / A30 Pro: modelli nel catalogo e scheda riconosciuta dalla versione del firmware (la marca non la scrive), con X20 Pro e X40 Pro fra i candidati")
    run_suite("test_v225_k40_libusb.py", "Studia la macchina, K40 con il driver libusb-win32: motivo scritto quando non c'è collegamento, pyusb nell'installatore, prove K1–K3 attraverso pyusb (finto) fino alla scheda finta")
    run_suite("test_v225_k40_libusb.py", "Studia la macchina, K40 con il driver libusb-win32, nell'interfaccia Banco", "banco")
    run_suite("test_v225_k40_giro.py", "Studia la macchina, K40: ritorno a casa senza i 25 s di attesa e con «pronta» confrontato da vicino e da lontano, prova K4 «un solo lavoro» che conta i giri a fine corsa, pulsante «Fai tutte le prove» con i risultati spiegati")
    run_suite("test_v225_k40_giro.py", "Studia la macchina, K40, prove guidate nell'interfaccia Banco", "banco")
    run_suite("test_v225_test_forma.py", "Test materiale con la forma selezionata o con il pezzo di una foto (la zona con più grigi trovata da sola), richiesta di Stefano Modena")
    run_suite("test_v225_test_forma.py", "Test materiale con la forma o la foto nell'interfaccia Banco", "banco")
    run_suite("test_v225_telefono.py", "Telefono: frecce e joystick per muovere la testa (solo se permesso sul PC, a macchina ferma, laser spento, arresto da solo se il telefono tace), pagina con comandi in rilievo")
    run_suite("test_v225_telefono.py", "Telefono: frecce e joystick nell'interfaccia Banco", "banco")
    run_suite("test_v225_qt69.py", "Pacchetto per i Mac Intel con macOS 13 Ventura (pull request #29): menu tenuti vivi e guida senza filtro sempre acceso con PySide6 6.9, linea centrale giusta anche senza numba")
    run_suite("test_v226_k40_driver.py", "Driver K40 (M2 Nano), primo pezzo: codici di velocità con e senza la rincorsa, rette a passi, dal G-code ai comandi della scheda, letti da un lettore indipendente")
    run_suite("test_v226_ruida_estesa.py", "Studia la macchina, Ruida: la lettura estesa legge anche le impostazioni note fuori dalle zone (numero dell'impostazione e byte sul cavo), solo letture, in rete e su USB")
    run_suite("test_v226_veste_grafica.py", "Nuova veste grafica: icona con una misura per ogni uso e angoli trasparenti, logo nuovo in finestra, sito e installatori, schermata di avvio blu e arancio con il motto nella lingua del programma, almeno 4 secondi, nomi che scorrono a righe alternate")
    run_suite("test_v226_veste_grafica.py", "Nuova veste grafica nell'interfaccia Banco", "banco")
    run_suite("test_v226_verifica_grblhal.py", "Verifica del G-code con le schede GrblHAL che si riavviano uscendo dalla prova (Ortur): il lavoro parte quando la scheda è ripartita, senza $C in più, senza righe perse, con l'homing tenuto")
    run_suite("test_v226_verifica_grblhal.py", "Verifica del G-code con GrblHAL nell'interfaccia Banco", "banco")
    run_suite("test_v226_rapporti.py", "Dai rapporti del 24/11: anteprima dei lavori grandi con i trasferimenti a scelta, «Spezza» sulle forme chiuse, comandi dei nodi col tasto destro")
    run_suite("test_v226_rapporti.py", "Dai rapporti del 24/11 nell'interfaccia Banco", "banco")
    run_suite("test_v226_rotativo_z.py", "Rotativo sul motore della Z (interruttore della macchina): Y che diventa Z, prova del giro con il passo piccolo, conferme, passi della Z controllati, homing, contorno in X e Z, autofocus e frecce della Z spenti; simulatore con le impostazioni del rotativo di Giuseppe")
    run_suite("test_v226_rotativo_z.py", "Rotativo sul motore della Z nell'interfaccia Banco", "banco")
    run_suite("test_v226_k40_ponte.py", "K40 (M2 Nano) collegabile, funzione in prova: il ponte che parla GRBL alla scheda, con la scheda finta che segna ogni pericolo (laser acceso senza dati, D fuori dal lavoro, fuori dal piano): casa, frecce a pezzetti, lavori, pausa, stop, cavo staccato, verifica, verso degli assi")
    run_suite("test_v226_k40_ponte.py", "K40 (M2 Nano) collegabile nell'interfaccia Banco", "banco")
    run_suite("test_v227_k40.py", "K40 collegata dopo la prima prova sulla macchina vera: lavori con «I» e senza «C», il quadrato di Evo sulla scheda finta, frecce e contorno con uno spostamento veloce, «Continuo» a pezzi, joystick con la coda corta, attese stimate, diario dei byte")
    run_suite("test_v227_k40.py", "K40 collegata dopo la prima prova, nell'interfaccia Banco", "banco")
    run_suite("test_v229_k40.py", "K40 collegata: contorno a laser spento come un lavoro solo (niente soste agli angoli), campi della potenza spenti con la potenza sulla manopola, ogni livello inciso accende il laser")
    run_suite("test_v229_k40.py", "K40 collegata: contorno e campi della potenza, nell'interfaccia Banco", "banco")
    run_suite("test_v229_finestra.py", "Apri un'altra finestra: comando e menu, processo a parte con la sua sigla, salvataggio automatico per finestra, finestre chiuse male riconosciute e riaperte, una finestra vera avviata e uccisa")
    run_suite("test_v229_finestra.py", "Apri un'altra finestra nell'interfaccia Banco", "banco")
    run_suite("test_v229_hurricane.py", "Atomstack Hurricane (CO2 da 55 W) nel catalogo: area, velocità, porta seriale a 460800, fonte e nota tradotta, riconoscimento")
    run_suite("test_v229_avvio.py", "Schermata d'avvio fluida: le librerie pesanti si caricano a parte mentre la schermata si ridisegna di continuo")
    run_suite("test_v2210_strati_banco.py", "Banco: la scheda di uno strato non si allarga togliendo «Incidi» (Rino): «non inciso» sulla riga del nome, righe accorciate con «…»")
    run_suite("test_v230_homing.py", "Configurazione guidata: l'angolo dello 0 scelto non si perde (rapporto BCAB, Falcon A1): la freccia vale con «Sì» o «No», allarme o riavvio a metà spostamento non valgono, contrasto fra angolo e frecce: si chiede")
    run_suite("test_v230_homing.py", "Configurazione guidata: l'angolo dello 0 scelto non si perde, interfaccia Banco", "banco")
    run_suite("test_v235_falcon.py", "Creality Falcon (rapporti 4A62 e 9917): homing ricordato dopo i riavvii della scheda, freccia verso il finecorsa bloccata anche dopo un riavvio, allarme al bordo spiegato; Falcon A1 Pro riconosciuto dalla scheda e Wi-Fi guidato che dice di usare il cavo")
    run_suite("test_v235_falcon.py", "Creality Falcon (rapporti 4A62 e 9917) nell'interfaccia Banco", "banco")
    run_suite("test_v230_aria.py", "Macchina, pulsante Aria: con un lavoro in corso o in pausa si spegne e si accende subito (comando immediato di GRBL), il pulsante segue l'aria della scheda (rapporto 8595)")
    run_suite("test_v230_aria.py", "Macchina, pulsante Aria subito anche nel Banco", "banco")
    run_suite("test_v230_distanze_fisse.py", "Disegno, quote che tengono la distanza: chi segue tiene la distanza dal riferimento spostato, ridimensionato, ruotato o cambiato nei nodi; catene; giri e due legami sullo stesso asse rifiutati; un passo di Annulla; copie senza legami; file, piano ruotato e gruppi")
    run_suite("test_v230_distanze_fisse_ui.py", "Disegno, quote sul piano: per tutti, un passo di Annulla, dal vivo, doppio clic e tasto destro, G-code senza quote")
    run_suite("test_v230_distanze_fisse_ui.py", "Disegno, quote sul piano nell'interfaccia Banco", "banco")
    run_suite("test_v231_punto.py", "Lavoro e G-code, punto di partenza (9 pallini): con la partenza dal disegno un clic sposta solo il rombo e non rifà l'anteprima del lavoro (con una foto ci voleva qualche secondo); con la partenza dalla testa o dall'origine, con il rotativo e cambiando partenza si rifà")
    run_suite("test_v231_punto.py", "Lavoro e G-code, punto di partenza nell'interfaccia Banco", "banco")
    run_suite("test_v232_k40_raster.py", "Macchina K40 (scheda M2 Nano): foto e riempimenti nel modo raster della scheda, niente colpi a fine riga; stessi punti bruciati del lavoro normale (foto, riempimenti, casi apposta, 300 G-code a caso), uscita dal modo raster quando serve, ponte con stop, passo fra le righe")
    run_suite("test_v232_verifica_console.py", "Lavoro e G-code, verifica ($C): le righe e i loro «ok» non vanno uno per uno nella console (la finestra restava ferma con le foto grandi)")
    run_suite("test_v233_k40.py", "Macchina K40 (scheda M2 Nano): joystick come un movimento continuo a laser spento (niente scatti; chiuso al rilascio, dopo un silenzio, a un cambio di direzione o di velocità), ritorno al punto di partenza a fine lavoro, scala di grigi che diventa un retino, file di prova degli impulsi")
    run_suite("test_v233_appunti.py", "Copia e Incolla: dopo «Copia» il processo finisce senza errore (le forme copiate escono dagli appunti a fine processo)")
    run_suite("test_v233_rotativo_inverti.py", "Rotativo, «Inverti il senso di rotazione»: G-code con il solo asse del rotativo specchiato (Y e Z), contorno, frecce, «Continuo», joystick, «Prova: un giro», preferenze e rapporto; spunta spenta = G-code di prima")
    run_suite("test_v233_rotativo_inverti.py", "Rotativo, «Inverti il senso di rotazione» nell'interfaccia Banco", "banco")
    run_suite("test_v233_scala_percento.py", "Barra delle misure, casella della scala in percentuale: scala uniforme attorno al punto di riferimento, un passo di Annulla, di nuovo 100 % (anche con il cursore dentro), limiti, «150%» in L e A ma non negli altri campi, posto nella barra")
    run_suite("test_v233_scala_percento.py", "Barra delle misure, casella della scala in percentuale nell'interfaccia Banco", "banco")
    run_suite("test_v234_telefono_lucciola.py", "Controllo dal telefono, Lucciola: permesso solo per la sessione e con i movimenti, prima accensione dal PC, potenza sotto il tetto, spenta se il telefono tace, con «■», togliendo i permessi, con lavoro, allarme, Puntino, K40 e cavo staccato; frecce con la Lucciola del telefono")
    run_suite("test_v234_telefono_lucciola.py", "Controllo dal telefono, Lucciola, nell'interfaccia Banco", "banco")
    run_suite("test_v234_livelli_predefiniti.py", "Livelli dei progetti nuovi (Richmond): Usa questi livelli per i progetti nuovi, file importati, dopo la riapertura, progetti salvati, ritorno alla fabbrica")
    run_suite("test_v234_livelli_predefiniti.py", "Livelli dei progetti nuovi nell'interfaccia Banco", "banco")
    run_suite("test_v234_k40_righe_un_verso.py", "Macchina K40 (scheda M2 Nano): righe in un verso solo (file degli impulsi, riempimenti e foto non bidirezionali) nel modo raster con due «G» come MeerK40t, niente giro della scheda a ogni riga; stessi punti bruciati, guasti messi apposta, 300 G-code a caso, ponte con FLC_K40_SENZA_GIRI e FLC_K40_RASTER")
    run_suite("test_v2311_k40_spostamenti_lenti.py", "Macchina K40 (scheda M2 Nano): foto e riempimenti nel modo raster anche con «Spostamenti a vuoto più lenti» (rapporti 5554 e 8F10): stessi punti bruciati, nessuna inversione a piena velocità, matrice lavori × spostamenti lenti, bordo, casi costruiti, G-code GRBL invariato, 200 G-code a caso, guasti messi apposta")
    run_suite("test_v235_tempo_restante.py", "Lavoro e G-code, tempo rimanente (Deborah K.): pesato riga per riga con la stima, senza le pause e senza le righe ancora nel buffer della scheda, levigato e mai in risalita; lavori simulati, simulatore e finestra")
    run_suite("test_v235_tempo_restante.py", "Tempo rimanente nell'interfaccia Banco", "banco")
    run_suite("test_v235_note_progetto.py", "Note del progetto (Costanzo): linguetta «Note» in basso a destra del piano, foglietto che si apre e si chiude, salvate nel progetto e mai pubblicate nella Galleria; non disturba disegno, scorciatoie, vista d'insieme")
    run_suite("test_v235_note_progetto.py", "Note del progetto nell'interfaccia Banco: senza coprire pannelli e isole", "banco")
    run_suite("test_v235_salva_dxf.py", "Salvare il disegno in DXF (Modesto): forme in polilinee e spline esatte, un layer per livello con il suo colore, millimetri e coordinate del piano; andata e ritorno, menu File, nomi dei layer, guasti messi apposta")
    run_suite("test_v235_salva_dxf.py", "Salvare il disegno in DXF nell'interfaccia Banco", "banco")
    run_suite("test_v235_ritaglio_foto.py", "Foto ritagliata a forma (rapporto 3536, Daniel Z.): una foto già ritagliata più una forma nuova prende la forma nuova e non la somma delle due; «Ritaglia con la forma» con una foto e una forma ritaglia la foto; Annulla, Togli il ritaglio, disegni come prima, guasti messi apposta")
    run_suite("test_v235_ritaglio_foto.py", "Foto ritagliata a forma, una forma nuova su una foto già ritagliata, nell'interfaccia Banco", "banco")
    run_suite("test_v235_macro.py", "Movimento, macro (idea di Mauro D.): pulsanti personali con poche righe di G-code; commenti e righe sbagliate, conferma per laser acceso e impostazioni della scheda, M5 aggiunto alla fine, solo con la macchina ferma e pronta, mai con la K40, finestra per scriverle, pannello che non si allarga")
    run_suite("test_v235_macro.py", "Movimento, macro nell'interfaccia Banco (Officina)", "banco")
    run_suite("test_v236_allinea_primo.py", "Allinea e Centra (Schivo): la forma selezionata per prima resta ferma e le altre si allineano a lei; una forma bloccata fa da riferimento (prima non succedeva niente); riquadro e Seleziona tutto come sempre; Annulla, Incolla, guida, traduzioni, guasti messi apposta")
    run_suite("test_v236_allinea_primo.py", "Allinea e Centra sulla prima forma selezionata, nell'interfaccia Banco", "banco")
    run_suite("test_v236_camera_spenta.py", "Camera: su un'installazione nuova si parte con «Nessuna telecamera» e la webcam del PC non si accende; chi usava già il programma non cambia niente; ⟳ cerca lo stesso, guasto messo apposta")
    run_suite("test_v236_camera_spenta.py", "Camera spenta di partenza su un'installazione nuova, nell'interfaccia Banco", "banco")
    run_suite("test_v236_passate_per_forma.py", "Livelli in Linea con più passate (Costanzo): con «Tutte le passate su una forma, poi la successiva» ogni forma si finisce prima di andare alla prossima, fori prima del contorno, linee aperte avanti e indietro, meno strada a vuoto; senza la spunta G-code identico a prima; ponticelli, Z a ogni passata, file del progetto, finestra del livello, guasti messi apposta")
    run_suite("test_v236_passate_per_forma.py", "Tutte le passate su una forma per volta, nell'interfaccia Banco", "banco")
    run_suite("test_v236_materiali_lingue.py", "Libreria materiali nella lingua dell'interfaccia (PeterZ): nomi, note e operazione tradotti, dati in italiano, niente doppioni salvando, nome del livello")
    run_suite("test_v236_materiali_lingue.py", "Libreria materiali nella lingua dell'interfaccia, nell'interfaccia Banco", "banco")
    run_suite("test_v236_lucio.py", "Lucio, l'assistente in prova (solo in italiano): l'archivio delle risposte cita solo comandi, schede della guida e scritte che esistono; ogni comando chiesto per nome viene trovato; domande con parole proprie, domande che non c'entrano, tono; «guardo io» sullo stato vero; pulsante accanto alla ricerca, fumetto, Mostrami che apre il menu e lo evidenzia, niente menu né voli mentre il laser lavora, Senza voli, Spento; la domanda anonima parte solo con il sì della persona e solo ripulita; in un'altra lingua non c'è; guasti messi apposta")
    run_suite("test_v236_lucio.py", "Lucio, l'assistente in prova, nell'interfaccia Banco: pulsante accanto a «Cosa vuoi fare?», Mostrami apre la ricerca dei comandi", "banco")
    run_suite("test_v236_foto_misure.py", "Prepara foto (Evoluzione2, con video): toccando solo contrasto o gamma la foto resta grande com'è e dov'è, anche stirata, girata, ritagliata con una forma e con il contorno da tagliare; larghezza scritta, ritaglio nuovo, rotazione, Annulla, linee e riempimenti, guasto messo apposta")
    run_suite("test_v236_foto_misure.py", "Prepara foto che non cambia le misure, nell'interfaccia Banco", "banco")
    run_suite("test_v236_wifi_ray5.py", "Wi-Fi guidato con la Longer Ray5 Mini (rapporto 0A95, dBM): scheda con la sua rete e quella di casa insieme, indirizzo letto da $I, porta 8847, password sbagliata, le schede di prima non cambiano")
    run_suite("test_v236_wifi_ray5.py", "Wi-Fi guidato con la Longer Ray5 Mini, nell'interfaccia Banco", "banco")
    run_suite("test_v236_scatola_sola.py", "Scatola nera dell'invio, da sola: tempi fra righe mandate e confermate, righe in viaggio, soste, buffer vuoto, file dei tempi; mai il testo del G-code")
    run_suite("test_v236_scatola_nera.py", "Scatola nera dell'invio dentro il programma: lavoro al simulatore, rapporto di assistenza e registro salvato, K40 con scheda finta (lavoro chiuso per silenzio), finestra ferma, guasti messi apposta")
    run_suite("test_v236_scatola_nera.py", "Scatola nera dell'invio nell'interfaccia Banco", "banco")
    run_suite("test_v236_usb_registratore.py", "Registratore USB dell'incisore (in prova): lettura delle registrazioni, riconoscimento dell'incisore, file che tiene solo i suoi pacchetti, tempi fra righe e conferme, avvio e arresto con un programma finto, file grezzi cancellati")
    run_suite("test_v236_usb_finestra.py", "Registratore USB dell'incisore (in prova), finestra: solo con le funzioni in prova sbloccate, senza USBPcap, registrazione, invio all'assistenza, chiusura a registrazione accesa")
    run_suite("test_v236_usb_finestra.py", "Registratore USB dell'incisore (in prova), finestra nell'interfaccia Banco", "banco")
    run_suite("test_v237_integrita.py", "Verifica di integrità: lavoro fuori area bloccato in ogni lingua, numeri dei livelli dentro i limiti (progetti aperti, importati, assistente), salvataggio che non rovina il progetto di prima, allarme a metà lavoro, nessuna riga dopo Stop, ripresa con lo stato com'era, disegno smisurato rifiutato, nomi con un «a capo», guasti messi apposta")
    run_suite("test_v237_integrita.py", "Verifica di integrità nell'interfaccia Banco", "banco")
    run_suite("test_v237_sculpfun_s30_ultra.py", "Sculpfun S30 Ultra 11, 22 e 33 W nel catalogo (Michele V.): area vera e corsa della scheda, velocità e accelerazione di fabbrica, aria, riconoscimento di una scheda senza marca dall'area e dalle impostazioni di fabbrica, avviso sull'area, gli altri modelli com'erano, traduzioni, difetti rimessi apposta")
    run_suite("test_v237_richiesta_laser.py", "«Il tuo laser non c'è? Chiedi di aggiungerlo…» (Michele V.): richiesta di un modello nuovo dall'elenco dei modelli e dal menu Aiuto, testo che parte mostrato prima, dati della scheda senza rete né porte, invio con il ricevitore dei rapporti, mail già scritta, traduzioni, difetti rimessi apposta")
    run_suite("test_v237_richiesta_laser.py", "Richiesta di un laser nuovo, nell'interfaccia Banco", "banco")
    run_suite("test_v237_lucio_cerchio.py", "Lucio e il cerchio (Ale): le domande sul cerchio portano allo strumento «Ellisse e cerchio» e non alla Serie circolare; copie, testo in cerchio e gli altri strumenti restano dov'erano; ovale e linea; con Mostrami Lucio parte dal suo riquadro nel pannello, che resta vuoto, e ci ritorna; difetti rimessi apposta")
    run_suite("test_v237_lucio_cerchio.py", "Lucio e il cerchio, nell'interfaccia Banco", "banco")
    run_suite("test_v237_rilevatore.py", "Rilevatore in testa, prova e taratura dentro FreeLaserCut (in prova, sotto password): scheda e camera finte con le foto in ritardo, taratura in due passi, consiglio sull'altezza della testa e spessore, linea girata rifiutata, telecamere di FreeLaserCut chiuse e riaperte, rapporto senza porte, traduzioni, difetti rimessi apposta")
    run_suite("test_v237_rilevatore.py", "Rilevatore in testa, nell'interfaccia Banco", "banco")
    # 0.23.8
    run_suite("test_v238_invio_ridisegno.py", "Il ridisegno del piano non ferma l'invio (Evoluzione2, foto Stella): niente paintEvent in Python sul piano, lavoro a tratti corti al simulatore con la finestra aperta, anteprima riusata come immagine mentre la testa si muove, misura dei disegni, meccanismo in piccolo")
    run_suite("test_v238_invio_ridisegno.py", "Il ridisegno del piano non ferma l'invio, nell'interfaccia Banco", "banco")
    run_suite("test_v238_gdrive.py", "Google Drive (in prova, sotto password): aprire e salvare i file sul Drive della persona con un Google finto; nomi dei file ostili, client, collegamento dal browser con ascolto locale, vita delle chiavi, elenco, scaricare, salvare e aggiornare, cartelle scelte e collegate, «Salva» che aggiorna il file sul Drive, risposte ostili e rinvii, finestre, che cosa resta sul disco e nel rapporto, informativa privacy")
    run_suite("test_v238_gdrive.py", "Google Drive, nell'interfaccia Banco", "banco")
    run_suite("test_v238_lucio_inglese.py", "Lucio in inglese (Ale): stesse schede dell'italiano con i nomi veri dei comandi in inglese; con l'interfaccia in inglese Lucio c'è, trova i comandi per nome, risponde a domande scritte con parole proprie, dice «non lo so» alle parole a caso; pannello, Show me e domanda anonima in inglese; nessuna frase senza traduzione; l'italiano com'era, nelle altre lingue niente Lucio; guasti messi apposta")
    run_suite("test_v238_lucio_inglese.py", "Lucio in inglese, nell'interfaccia Banco", "banco")
    # 0.23.9
    run_suite("test_v239_catalogo.py", "OMTech K40+ e SWIITOL E18 PRO nel catalogo (richieste degli utenti): area, velocità, G55, fonti, note tradotte con i nomi veri dei comandi, riconoscimento dalle schede vere, guasto messo apposta")
    run_suite("test_v239_lucio_tedesco.py", "Lucio in tedesco: stesse schede dell'italiano con i nomi veri dei comandi in tedesco, dieresi e ß in tutti i modi, comandi trovati per nome, domande con parole proprie, «non lo so» alle parole a caso, pannello e «guardo io» in tedesco, nessuna frase senza traduzione, nelle altre lingue niente Lucio, guasti messi apposta")
    run_suite("test_v239_lucio_tedesco.py", "Lucio in tedesco, nell'interfaccia Banco", "banco")
    run_suite("test_v239_calibrazione.py", "Calibrazione delle telecamere in una finestra sola (Ale): due colonne, camera della testa e camera dall'alto, passi che si aprono uno dopo l'altro secondo camera, laser e calibrazione valida; i pulsanti chiamano i comandi di sempre, che restano dove sono; regolazioni di fino chiuse; traduzioni; guasti messi apposta")
    run_suite("test_v239_calibrazione.py", "Calibrazione delle telecamere, nell'interfaccia Banco", "banco")
    run_suite("test_v239_zona.py", "Zona vietata alla testa (Ale): zone pulite, cerchio e ingombro della testa, strade intorno a una o più zone, G-code seguito come GRBL (G53, G55, G92, archi, laser acceso), lavori fatti girare o rifiutati (laser acceso, overscan, arrivo dentro, nessuna strada), lavoro vero, scheda simulata (frecce, «Vai a», lavori, Contorno, homing), finestra, progetto e profilo salvati; alzata con la Z: righe rilette come la scheda, ogni movimento della scheda simulata spiato, lavoro fermato a testa alzata, ripresa senza movimenti della Z, limiti software, prova in due passi confermata dalla persona, profili condivisi; guasti messi apposta")
    run_suite("test_v239_zona.py", "Zona vietata alla testa, nell'interfaccia Banco", "banco")
    run_suite("test_v239_anteprima_spostata.py", "Oggetti «doppi con un offset» dopo il Contorno (rapporti 750D e 202D): è l'anteprima arancione del lavoro; con la partenza dalla testa o dall'origine sta dove il laser inciderà e ora ha il cartellino «qui verrà inciso»; trascinando le forme sparisce subito, durante un lavoro resta; guasti messi apposta")
    run_suite("test_v239_anteprima_spostata.py", "Anteprima spostata, nell'interfaccia Banco", "banco")
    run_suite("test_v239_svg_migliorie.py", "Sfumature SVG, tre migliorie misurate contro rsvg-convert: regola di riempimento nonzero (foro pieno con i sottopercorsi nello stesso verso, stella intrecciata; evenodd quando il file lo dice), contorno sfumato come fascia (prima: figura riempita di nero) con tratteggio, angoli, punte, scala diversa in X e Y, trasparenza, troppo sottile → linea su C01; grigio trasparente sopra un grigio pieno mescolato; file normali identici a prima; guasti messi apposta")
    run_suite("test_v239_svg_migliorie.py", "Sfumature SVG, tre migliorie, nell'interfaccia Banco", "banco")
    run_suite("test_v239_zoom_lavoro.py", "Zoom durante il lavoro (Evoluzione2): tratti accesi dell'anteprima a 1 pixel (Qt li disegna per la strada veloce); passi della rotella con il lavoro «Stella» da 43 000 righe e la testa che si muove: da 0,4-2,8 s a 15-40 ms; guasto voluto con la penna da 1,2")
    run_suite("test_v239_zoom_lavoro.py", "Zoom durante il lavoro, nell'interfaccia Banco", "banco")
    run_suite("test_v2310_calibrazione_potenza.py", "Calibrazione della camera dall'alto (Mauro): potenza e velocità dei dischi scelte nel pannello, partenza secondo la potenza del laser, ricordate nel profilo; disco di prova dove sta la testa (relativo, torna al punto, laser spento); guasti voluti")
    run_suite("test_v2310_calibrazione_potenza.py", "Potenza dei dischi della calibrazione, nell'interfaccia Banco", "banco")
    run_suite("test_v2310_zone_conferme.py", "Zone vietate, conferme e casi (Ale): homing con conferma ogni volta, frecce senza homing una conferma per collegamento, posizione persa, macchina senza finecorsa con «Non chiedere più», rotativo sul Y (zone spente) e sulla Z, zona spenta, spegnere una zona del progetto dal rifiuto, progetto di un'altra macchina, avviso con la partenza dalla testa")
    run_suite("test_v2310_zone_conferme.py", "Zone vietate, conferme e casi, nell'interfaccia Banco", "banco")
    run_suite("test_v2311_segnalazioni.py", "Segnalazioni del 1/12: Carverall K15 Pro nel catalogo (LASER-8E0D: valori della scheda vera, fonte, nota tradotta, riconoscimento dalla scheda); collegati al simulatore senza saperlo (rapporto A04F): il simulatore non viene più proposto prima della porta con il laser, lo stato dice «simulatore» e non è verde, avviso con «Collega il laser su …», niente avviso senza laser al PC; Google Drive per tutti (client dentro gli installatori dal segreto del repository, mai stampato né nel codice; comandi per tutti solo con l'app verificata da Google); guasti voluti")
    run_suite("test_v2311_segnalazioni.py", "Segnalazioni del 1/12, nell'interfaccia Banco", "banco")
    run_suite("test_v2310_zone_anteprima_vera.py", "Anteprima sempre uguale al percorso vero con le zone vietate (Ale, 1/12): finestra «Anteprima…», piano, zone cambiate con l'anteprima aperta, lavoro che non partirebbe (in rosso), partenza dalla testa senza macchina, G-code da file, lavoro esterno, macchina collegata con la testa spostata; regola sul codice (nessuna anteprima fuori dal percorso vero); guasti voluti")
    run_suite("test_v2310_zone_anteprima_vera.py", "Anteprima sempre uguale al percorso vero con le zone vietate, nell'interfaccia Banco", "banco")
    run_suite("test_v2310_zone_anteprima.py", "Zone vietate, anteprima con il percorso vero (Ale): giri intorno (viola, con le frecce) e alzate sul piano, uguali alle strade che partono verso la scheda; G-code da file; lavoro dalla testa senza scheda")
    run_suite("test_v2310_zone_anteprima.py", "Zone vietate, anteprima con il percorso vero, nell'interfaccia Banco", "banco")
    run_suite("test_v2310_zone_mouse.py", "Zone vietate spostate e allargate con il mouse sul piano (Ale): da dentro si sposta, dalle maniglie si allarga (il cerchio resta cerchio), profilo e progetto, «Annulla», forma sopra la zona, durante un lavoro, altri strumenti, piano ruotato e X invertito")
    run_suite("test_v2310_zone_mouse.py", "Zone vietate spostate e allargate con il mouse, nell'interfaccia Banco", "banco")
    run_suite("test_v2310_galleria_caselle.py", "Galleria, caselle ordinate (Ale): quadrate e tutte uguali, senza il bianco intorno e tagliate al centro, titolo su una riga, anteprima intera fermandosi con il mouse e cliccando, cursore della grandezza ricordato, anteprima condivisa con linee più spesse e casella d'esempio")
    run_suite("test_v2310_galleria_caselle.py", "Galleria, caselle ordinate, nell'interfaccia Banco", "banco")
    run_suite("test_v2310_coperchio_falcon.py", "Coperchio aperto durante il lavoro sul Creality Falcon A1 (rapporto 7A1E, Roberto C.): «ERROR:24.» e «unsealed state» con la scheda in Hold → avviso con «Riprendi» una volta per apertura, pulsante Pausa/Riprendi che segue la macchina (Classica e Banco), ripresa dal pulsante della macchina, nessun errore del lavoro, pausa della persona non annullata; guasti voluti")
    run_suite("test_v2310_coperchio_falcon.py", "Coperchio aperto sul Falcon A1, nell'interfaccia Banco", "banco")
    run_suite("test_v2310_lucchetto.py", "Lucchetto delle proporzioni (Ale): un po' più grande (20 pixel, icona 14), tutto verde quando è aperto e com'era quando è chiuso (colore vero dei pixel); chiuso L e A cambiano insieme, aperto no")
    run_suite("test_v2310_lucchetto.py", "Lucchetto delle proporzioni, nell'interfaccia Banco", "banco")
    run_suite("test_v2311_misura_aggancio.py", "Misura che si attacca al bordo e a squadra (un utente, via Ale): se nessun nodo, angolo o centro è vicino il capo va sul contorno; trascinando, sul punto dove la misura incontra il lato ad angolo retto (anche sui cerchi, sulla curva vera); nodi e angoli vincono sempre; Alt, Maiusc, aggancio spento, gruppi, foto, forme pesanti, tempi; scritte dell'aggancio tradotte in cinque lingue; guasti messi apposta")
    run_suite("test_v2311_misura_aggancio.py", "Misura che si attacca al bordo e a squadra, nell'interfaccia Banco", "banco")
    run_suite("test_v2310_coperchio.py", "Coperchio aperto (rapporto 0CB6, Atomstack Hurricane): «ALARM:13» con «Check door» e «ALARM:Door Open» spiegati invece di «Allarme sconosciuto»; calibrazione e disco di prova non partono e lo dicono; guasto voluto")
    run_suite("test_v2310_catalogo.py", "Catalogo: Ortur R2 Smart (10 W / 1,3 W IR e 20 W), chiesta con «Il tuo laser non c'è?»: aree e velocità dalla pagina ufficiale, guasto voluto")
    run_suite("test_v2311_nano_duo.py", "Galvo in prova: Longer Nano Duo (rapporto FDBB): voce solo con le funzioni in prova, riconoscimento dalla scheda, M98/M99, avviso infrarosso, dati della rete nascosti nel rapporto, guasti voluti")
    run_suite("test_v2311_taratura.py", "Tara il materiale, in un colpo (in prova): il calcolo su tessere sintetiche con la risposta nota (legno, MDF senza trama, ardesia che schiarisce, materiale che scava, laser debole e forte, alone): ginocchio entro ±10 %, celle e ordine mescolati, cella zero e ripetuta, stesso generatore del livello (cambia solo la potenza), esposizione, rumore, camera da 2 a 8 px/mm, camera mossa o ruotata (si ferma), mai «alta» con una foto guasta, materiali vietati, archivio e dominio di validità; guasti voluti")
    run_suite("test_v2311_taratura_ui.py", "Tara il materiale (in prova): la finestra con la macchina simulata e la camera finta: quattro modi, casi esclusi con il motivo, due giri veri (segni solo nelle celle, cella zero intatta), risultato entro ±10 %, Applica con Annulla, Salva; Stop a metà giro; guasti voluti")
    run_suite("test_v2311_taratura_ui.py", "Tara il materiale, nell'interfaccia Banco", "banco")
    run_suite("test_v2311_atomstack_maker.py", "Atomstack Maker A10 V2 e A5 V2 nel catalogo: righe, profilo, fonte, nota in 5 lingue, riconoscimento; guasto voluto")
    run_suite("test_v2311_pulsanti.py", "Pulsanti con più corpo e Tara il materiale con il foglio di stile vero: nessuna misura cambia, nessun pulsante troppo basso, i quattro modi su due righe; guasti voluti")
    run_suite("test_v2311_pulsanti.py", "Pulsanti con più corpo, tema chiaro", "chiaro")
    run_suite("test_v2311_pulsanti.py", "Pulsanti con più corpo, nell'interfaccia Banco", "banco")
    run_suite("test_v2311_pulsanti.py", "Pulsanti con più corpo, Banco e tema chiaro", "banco", "chiaro")
    run_suite("test_v2311_avvio_clic.py", "Schermata d'avvio (Ale): un clic, Esc o Invio vanno avanti a finestra pronta (il clic durante il caricamento è ricordato, la schermata non sparisce), «Clic per continuare» solo durante l'attesa; pastiglia «Verso la 1.0» dopo la versione (dalla 1.0 «Anteprima» solo nel canale anteprima), dentro la fascia in 6 lingue, messaggio mai sull'autore; 1.0 stabile e anteprima finte; guasti voluti")
    run_suite("test_v2311_avvio_cartella.py", "Doppio clic su un progetto (segnalazione del 3/12): Python non carica più moduli dalla cartella del progetto (serial.py, numpy.py… accanto al file), difesa in __main__ e -P in tutti gli avvii di Windows e dello Store, avvio vero da una cartella trappola, cartella «freelasercut» finta, associazione dei vecchi .fbrn, guasti voluti")
    run_suite("test_v2311_riesame.py", "Riesame prima della pubblicazione: un profilo condiviso non porta righe di inizio o fine lavoro diverse da quelle dei laser del catalogo (M98, M99, G4), il Nano Duo esportato si reimporta, il parcheggio dopo l'homing vale solo per l'homing chiesto (guardia, allarme, scadenza, stacco); guasti voluti")
    run_suite("test_v2311_riesame.py", "Riesame prima della pubblicazione, Banco", "banco")
    run_suite("test_v2311_livello_nascosto.py", "Forme aggiunte su un livello nascosto (Ale, 4/12: «ne creo un'altra e la precedente sparisce»): il livello torna visibile nella stessa azione e la barra di stato lo dice; disegno vero con il mouse e controllo dei pixel, strumento bloccato e no, duplica, incolla, gruppi, annulla e ripeti; guasto voluto")
    run_suite("test_v2311_livello_nascosto.py", "Forme aggiunte su un livello nascosto, Banco", "banco")
    run_suite("test_v2312_stop_avvia.py", "Stop e subito Avvia (riesame della 0.23.11, sicurezza): il lavoro nuovo aspetta il saluto della scheda dopo il reset, con il saluto in ritardo di 0, 50, 300 e 1000 ms, in M3 e in M4; un lavoro abbandonato per un riavvio finisce comunque con M5; laser spento anche a testa ferma; guasti messi apposta")
    run_suite("test_v2312_linea_centrale.py", "Linea centrale dei tratti che non blocca più il programma con le foto (Stefano): unione delle catene per vicinanza, stesse scelte e stesso tracciato di prima, tempi con migliaia di catene, finestra Vettorizza immagine; guasti messi apposta")
    run_suite("test_v2312_fine_lavoro.py", "A lavoro finito il piano resta libero (rapporto 87C5, Creality Falcon A1): anteprima e scia arancioni spariscono da sole; dopo uno Stop, un'interruzione o la sola Verifica restano; guasti voluti")
    run_suite("test_v2312_fine_lavoro.py", "A lavoro finito il piano resta libero, Banco", "banco")
    run_suite("test_v2312_impostazioni.py", "Impostazioni rovinate che bloccavano l'avvio (riesame, N3): letture con tipo e limiti in un punto solo, le cinque chiavi che fermavano la finestra, giro di tutte le chiavi con valori rovinati, «Avvia con le impostazioni predefinite» con quelle di prima messe da parte, guasti voluti")
    run_suite("test_v2312_impostazioni.py", "Impostazioni rovinate che bloccavano l'avvio, Banco", "banco")
    run_suite("test_v2312_progetto_livello.py", "Progetto che si salvava e non si riapriva più (D2): livello di una forma non numerico, infinito o enorme rimesso a posto al caricamento, guasto voluto")
    run_suite("test_v2312_profilo_avviso.py", "Profilo della macchina non leggibile (N4): avviso chiaro quando si ripiega sul profilo di partenza, numeri non finiti rifiutati (mai più «Snan»), guasto voluto")
    run_suite("test_v2312_profilo_avviso.py", "Profilo della macchina non leggibile, Banco", "banco")
    run_suite("test_v2312_mcp_avvio.py", "Server MCP avviato da una cartella con moduli finti (N8): pulizia dei percorsi come all'avvio del programma, «-P» nel comando di «Collega Claude», guasti voluti")
    run_suite("test_v2312_recupero.py", "Recupero dopo un arresto con il salvataggio automatico rovinato (N7): frase chiara, file messo da parte, progetto aperto intatto, guasto voluto")
    run_suite("test_v2312_recupero.py", "Recupero con il salvataggio automatico rovinato, Banco", "banco")
    run_suite("test_v2312_livelli_nascosti.py", "Livelli nascosti mai selezionabili (N10b): clic, rettangolo, Seleziona tutto, Inverti, Seleziona speciale, forme del livello, livello nascosto con le forme selezionate, Elimina e Sposta, gruppi misti, Cambia livello, guasti voluti")
    run_suite("test_v2312_livelli_nascosti.py", "Livelli nascosti mai selezionabili, Banco", "banco")
    run_suite("test_v2312_betulla.py", "Libreria dei materiali: tagli del compensato di betulla dalla tabella ufficiale AlgoLaser (22 e 40 W), adattati dai watt della riga e non dai 48 W del B1, tutte le altre voci identiche a prima, niente incisione e niente ulivo, voce dell'utente, traduzioni, guasti voluti")
    run_suite("test_v2312_disco_motori.py", "Calibrazione della camera, disco di controllo fuori posto: il messaggio nomina anche i motori spenti da fermi ($1 sotto 255, con il valore da rimettere), solo quando la scheda l'ha detto; traduzioni, guasto voluto")
    run_suite("test_v2312_nomi_programmi.py", "Nomi dei programmi di altri nei file pubblici (codice, CHANGELOG, README, sito, lingue, schede di Lucio): solo le eccezioni scritte una per una; Lucio dice che è un assistente automatico (tre lingue, riga intera nel pannello); guasti voluti")
    run_suite("test_v2312_nomi_programmi.py", "Nomi dei programmi di altri e riga di Lucio, Banco", "banco")
    run_suite("test_v2312_stop_emergenza.py", "Lo Stop non è un arresto di emergenza: la parola e le sue traduzioni solo per il pulsante vero della macchina o fra le domande a Lucio; scheda d'aiuto (sei lingue) e scheda di Lucio (tre lingue) lo dicono; guasti voluti")
    run_suite("test_v2312_livello_in_incisione.py", "Segno del livello in incisione (idea di Schivo): simbolo sul livello che il laser sta incidendo e spunta su quelli finiti, scritta «In incisione: C07 · livello 2 di 3»; riga in esecuzione stimata con limiti certi e tempo, tre livelli corti sulla scheda simulata, pausa, Stop, ripresa, altro piano, G-code esterno, G-code e invio identici, guasti voluti")
    run_suite("test_v2312_livello_in_incisione.py", "Segno del livello in incisione, Banco", "banco")
    run_suite("test_v2312_novita_lettore.py", "Novità delle versioni, il lettore del CHANGELOG: versioni e voci del file vero contate in modo indipendente, titoli, crediti dell'elenco chiuso, sicurezza, forme del file (fine riga, BOM, paragrafi, date, doppioni, byte non validi, 50 MB), i quattro posti del file e gli script di costruzione, nuove per te, solo le principali, ricerca, guasti voluti")
    run_suite("test_v2312_novita.py", "Novità delle versioni, la finestra: versioni aperte, «Solo le principali», dettaglio con mouse e tastiera, ricerca, voce di sicurezza, date in lettere, file mancante, solo collegamenti https e nessuna immagine, menu Aiuto, Informazioni, aggiornamento, Lucio, avvio senza leggere il file, segno «nuova per te», striscia dopo l'aggiornamento, titoli tradotti, informativa, guasti voluti")
    run_suite("test_v2312_novita.py", "Novità delle versioni, Banco", "banco")
    run_suite("test_v2312_importa_progetto.py", "Importare un progetto .flcut dentro quello aperto (Francesco): livelli liberi, uguali, diversi (livello libero con i suoi parametri), nessun livello libero, attrezzi; identificativi, distanze fisse, foto, piani di lavoro; posizioni, trascinamento, annulla e ripeti, variabili dei testi che restano, file rovinato, progetto vuoto che si apre come prima; guasti voluti")
    run_suite("test_v2312_importa_progetto.py", "Importare un progetto .flcut dentro quello aperto, Banco", "banco")
    run_suite("test_v2312_ikier_x5.py", "iKier X5 Pro 5W nel catalogo (Francesco); 410 × 380 senza marca: si sceglie fra i due modelli")
    run_suite("test_v2312_porte_tendina.py", "La tendina delle porte si rilegge quando si apre e dopo «Riconosci la macchina» (Francesco)")
    run_suite("test_v2312_porte_tendina.py", "La tendina delle porte si rilegge quando si apre e dopo «Riconosci la macchina» (Francesco), Banco", "banco")
    run_suite("test_v2312_foto_memoria.py", "Foto enormi (Marcello, 1306): griglia a fasce con gli stessi numeri, G-code come la 0.23.11, memoria, avviso «Memoria insufficiente»")
    run_suite("test_v2312_foto_memoria.py", "Foto enormi (Marcello, 1306): griglia a fasce con gli stessi numeri, G-code come la 0.23.11, memoria, avviso «Memoria insufficiente», Banco", "banco")
    run_suite("test_v2312_motori_fermi.py", "Motori alimentati da fermi nelle calibrazioni (Jens, Ortur R2): $1=255 e ritorno, valore di prima su disco, custode, casella, Taratura, copie della scheda")
    run_suite("test_v2312_motori_fermi.py", "Motori alimentati da fermi nelle calibrazioni (Jens, Ortur R2): $1=255 e ritorno, valore di prima su disco, custode, casella, Taratura, copie della scheda, Banco", "banco")
    run_suite("test_v2312_motori_calibrazione.py", "Calibrazione a dischi sulla scheda simulata che spegne i motori da fermi: con la casella riesce, senza si accorge; Annulla e allarme rimettono $1")
    run_suite("test_v2312_taratura_energia.py", "Taratura in un colpo, sicurezza (Ale): tetto in energia dalle tabelle ufficiali, matrice di 6000 casi, salita limitata, fermata, velocità di prova, watt, tempo calcolato")
    run_suite("test_v2312_taratura_energia.py", "Taratura in un colpo, sicurezza (Ale): tetto in energia dalle tabelle ufficiali, matrice di 6000 casi, salita limitata, fermata, velocità di prova, watt, tempo calcolato, Banco", "banco")
    run_suite("test_v2312_mecpow_x5.py", "Catalogo: Mecpow X5 22W (dati di un rivenditore, detto nella nota), scelta con l'X5 Pro 33W dove la scheda non li distingue, traduzioni, guasti voluti")
    run_suite("test_v2313_banco_colore_strato.py", "Banco: il colore accanto al nome dello strato è un pulsante (Ale): con una selezione sposta quegli oggetti su un altro livello (nasce lo strato nuovo), senza selezione cambia colore a tutto lo strato che tiene le sue impostazioni; colore già usato, forme bloccate, gruppi, altri piani, foto, T1, Annulla e Ripeti, G-code identico, tastiera, traduzioni, aiuto, Lucio; guasti messi apposta", "banco")
    run_suite("test_v2313_banco_colore_strato.py", "Cambio di colore di uno strato: il calcolo, e l'interfaccia Classica che resta com'era", "classica")
    run_suite("test_v2313_livelli_ovunque.py", "Banco, livelli a portata di mano (Ale): la freccetta delle misure allarga davvero la barra, il livello della selezione è un pulsante sempre in vista (1100–1760 px, Officina aperta e chiusa), «+ Nuovo strato…» con lo strato vuoto che si vede subito, «Livello» al centro del menu del tasto destro, comando «Cambia livello (colore)…», traduzioni, aiuto, Lucio; guasti messi apposta", "banco")
    run_suite("test_v2313_livelli_ovunque.py", "Comando «Cambia livello (colore)…» nell'interfaccia Classica: prossimi disegni, selezione, barra dei colori", "classica")
    run_suite("test_v2311_ortur_r2.py", "Ortur R2 (Jens): riconosciuta da «[MODEL:Ortur R2]»; calibrazione della camera con il disco di controllo (passi persi detti chiaramente: cinghie) e foto finale senza la testa; guasto voluto")
    run_suite("test_v2311_parcheggio.py", "Parcheggio della testa dopo l'homing (Falcon A1, Roberto C.): punto per ogni scelta, Falcon A1 dietro a sinistra di partenza, solo per l'homing chiesto dall'utente, scheda Macchina; guasto voluto")
    run_suite("test_v2311_parcheggio.py", "Parcheggio della testa dopo l'homing, nell'interfaccia Banco", "banco")
    run_suite("test_v2310_lucio_reazioni.py", "Piccole reazioni di Lucio: regole sulla parola, faccia nel pannello (solo sulla figura, sale e se ne va, risposta uguale), guasto voluto")
    run_suite("test_v2310_lucio_reazioni.py", "Piccole reazioni di Lucio, nell'interfaccia Banco", "banco")
    run_suite("test_v2311_lucio_parolacce.py", "Lucio e le parolacce (Ale): una battuta per ogni parolaccia, sempre la stessa per la stessa domanda, mai offensiva; la parolaccia non cambia la risposta; schede nuove dalle domande girate da Ale (più fogli, porta USB, ruotare, recupero, area di lavoro, finecorsa, allarmi, sistemi, gratis, tema, lavoro lungo, misure, materiali, bordi bruciati, fumo, scatti, salvare un materiale); inglese e tedesco come prima; guasti voluti")
    run_suite("test_v2311_lucio_parolacce.py", "Lucio e le parolacce, nell'interfaccia Banco", "banco")
    run_suite("test_v2310_rotella_incolla.py", "Rotella, Incolla e Misura del lato (Francesco, Valerio, un utente): passando sopra un lato con lo strumento Misura se ne legge la lunghezza (dritto, curva, circonferenza; lato spezzato in fila = uno; angoli arrotondati separati); la rotella non cambia i menu a scelta e le caselle con le frecce non cliccati e fa scorrere il pannello; Ctrl+V incolla un'immagine copiata nel browser come foto (misure di un file scaricato, nel punto del mouse), un SVG copiato come disegno, i file copiati; le forme di FreeLaserCut hanno la precedenza; niente da Internet; guasti messi apposta")
    run_suite("test_v2310_rotella_incolla.py", "Rotella, Incolla e Misura del lato, nell'interfaccia Banco", "banco")
    run_suite("test_v2311_testo_tracciato.py", "Testo su tracciato con le lettere rigide (Evoluzione2): su una curva disegnata a mano ogni lettera resta identica, solo spostata e ruotata (prima le lettere tonde venivano seghettate); sulla curva liscia il testo resta dove stava; buchi, puntini e accenti con la loro lettera; saldatura dopo; curva chiusa; distanza; salvataggio; guasti messi apposta")
    run_suite("test_v2311_testo_tracciato.py", "Testo su tracciato con le lettere rigide, nell'interfaccia Banco", "banco")
    run_suite("test_v239_avvicinamento.py", "Avvicinamento lento al disegno (Evoluzione2): la strada fino al primo tratto acceso a G1 S0 alla velocità scelta, dentro il lavoro G0 come prima, stessi tratti accesi; forme e foto, assoluto e posizione attuale; Contorno sul cavo, col puntino e sulla K40; caselle «Avvicinamento lento» e «Verifica completa» nella finestra; guasti voluti")
    run_suite("test_v239_avvicinamento.py", "Avvicinamento lento e verifica completa, nell'interfaccia Banco", "banco")
    run_suite("test_v239_verifica_rapida.py", "Verifica rapida (Evoluzione2: verifica lenta): alla scheda solo le righe che decidono il risultato; confronto con un modello della modalità di prova di GRBL 1.1h su 3000 lavori a caso con e senza guasti (stesso esito della verifica completa, stesso primo codice), foto vere da 133 000 righe → 1 800, simulatore (limiti software, errore alla riga giusta, verifica completa a richiesta, file senza G90), guasti voluti")
    run_suite("test_v239_mosaico_luce.py", "Mosaico omogeneo (Ale): la mappa della luce dentro l'immagine e il guadagno di ogni foto (per colore) ricavati dalle zone in comune; materiale uguale piatto sotto l'1,5 % (prima oltre il 5 %), toni lenti come il vero, dettagli e righe al loro posto senza linee doppie, differenze vere del materiale conservate, riflesso bruciato, una foto sola, foto senza zone in comune, tempi, guasti messi apposta")
    run_suite("test_v239_ok_persi.py", "Lavoro fermo a metà «senza allarmi» (rapporto 1D26, Falcon2): «ok» persi fino a riempire la finestra → scheda ferma, testa dove porta l'ultima riga → righe contate come confermate e il lavoro prosegue (tutte le righe arrivano una volta sola); più stalli; fine lavoro con più di 3 risposte perse; righe perse (testa altrove): nessun recupero e lo si dice; posizione non nota; pausa della persona; campo Bf:; guasti messi apposta")
    run_suite("test_v2313_rapporti_camere.py", "Rapporti del 6/12: foto intatte nei rapporti solo con il consenso, registri che non perdono il posto, elenco con le impronte, foto scelte dalla persona; misure complete della calibrazione della camera della testa anche quando si ferma presto; calibrazioni del piano con errori enormi rifiutate; camera non montata sulla testa; apertura lunga della camera senza fermare la finestra; motivo degli aggiornamenti che non arrivano; interfaccia all'apertura nel registro dei crash; guasti voluti")
    run_suite("test_v2313_rapporti_camere.py", "Rapporti del 6/12, Banco", "banco")
    run_suite("test_v2313_lotto_0712.py", "Rapporti del 7/12: test materiali con altezza delle scritte, note e cornice regolabile (potenza, velocità, passate), titolo che non esce dalla cornice; ATEZR P20 Plus 20W nel catalogo; Lucio: quale telecamera comprare e livelli; traduzioni; guasti voluti")
    run_suite("test_v2313_lotto_0712.py", "Rapporti del 7/12 nell'interfaccia Banco", "banco")
    run_suite("test_v2313_tutorial8.py", "Frasi rimaste in italiano viste nel Tutorial 8: prima riga della finestra di avvio (tempo, misure, righe) e nomi dei materiali dell'Anteprima, aperte davvero in en/es/fr/pt/de; guasti voluti")
    run_suite("test_v2313_tutorial8.py", "Frasi del Tutorial 8 nell'interfaccia Banco", "banco")
    run_suite("test_v2313_zone_assi.py", "Zone vietate (Ale, 6/12): dopo un giro intorno a una zona il disegno non si sposta più (righe con una sola coordinata, jog, pollici, Z, coordinate di lavoro; righe rilette come GRBL; due quadrati allineati; scheda simulata); anteprima giusta con assi invertiti e piano ruotato (16 combinazioni); guasti voluti")
    run_suite("test_v2313_zone_assi.py", "Zone vietate, giri e anteprima con assi invertiti, nell'interfaccia Banco", "banco")
    run_suite("test_v2313_testo_tracciato_urti.py", "Testo su tracciato senza lettere che si toccano (Ale, 6/12): spinta minima lungo la curva (curva stretta, spigolo), identico a prima dove non ci sono urti, punto d'aggancio fermo, lettere attaccate apposta, linea singola, curva chiusa corta, finestra, traduzioni, file, tempi; controllo con un metodo diverso; guasti voluti")
    run_suite("test_v2313_testo_tracciato_urti.py", "Testo su tracciato senza urti, nell'interfaccia Banco", "banco")
    run_suite("test_v2313_scheda_muta.py", "Scheda che non risponde (rapporto 9955, iKier): «In attesa» e «Non risponde» invece di «Pronta», riga del pannello Laser, Ctrl+X e riavvio dalle linee nel registro della comunicazione; scheda che si sveglia; scheda normale; traduzioni; guasti voluti")
    run_suite("test_v2313_scheda_muta.py", "Scheda che non risponde, nell'interfaccia Banco (pastiglia in alto)", "banco")
    run_suite("test_v2314_forbici_veloci.py", "Forbici svelte sui disegni vettorizzati (rapporto 73A8): coppie di riquadri con la griglia uguali al confronto di tutti con tutti, curve spianate in blocco identiche, tagli e punto più vicino uguali a prima su disegni a caso, geometria in memoria, tempi, strumento vero con clic e Annulla; guasti voluti")
    run_suite("test_v2314_forbici_veloci.py", "Forbici svelte, nell'interfaccia Banco", "banco")
    run_suite("test_v2314_rapporti_0712.py", "Domande e rapporti del 7/12: telecamera del piano che smette di mandare immagini (avviso, «Scatta ora» che non resta in silenzio, ⟳ che la riapre, riposo e risveglio lento senza falsi avvisi), data e versione dell'ultimo errore nel rapporto, due schede di Lucio in tre lingue; guasti voluti")
    run_suite("test_v2314_rapporti_0712.py", "Domande e rapporti del 7/12, Banco", "banco")
    run_suite("test_v2314_contorno_e_punti.py", "«Ripassa il contorno dopo il riempimento» (MicheleM, funzione in prova): lavoro identico senza spunta o senza funzioni in prova, perimetro per passate in più, potenza e velocità del contorno, fori, linee aperte, riempimento offset, M3, selezione, livello in incisione, limiti dei numeri, progetti vecchi, finestra del livello e tabella; i nove punti della scheda Laser più grandi e visibili (discussione 37): misura, contrasto calcolato e nel disegno vero, clic sempre sul punto più vicino; guasti voluti")
    run_suite("test_v2314_contorno_e_punti.py", "Ripassa il contorno e nove punti, nell'interfaccia Banco", "banco")
    run_suite("test_v2315_buffer_prova.py", "0.23.15, rapporto 1FAA (incisione in grigi a scatti su un diodo): la scheda dichiara un buffer grande ma non il nome del firmware, quindi si prova una volta sola se lo regge davvero (comandi innocui, a laser spento), si ricorda l'esito per quella scheda, e la fiducia si ritira al primo intoppo; il profilo non conserva più il nome del firmware della scheda letta prima; funzione in prova; guasti voluti")
    run_suite("test_v2315_buffer_prova.py", "Prova del buffer, nell'interfaccia Banco", "banco")
    run_suite("test_v2315_linea_guide_bordi.py", "0.23.15, due richieste di un utente: nello strumento Linea, tenendo Maiusc, una guida tratteggiata mostra la direzione a passi di 45° (il punto resta quello di prima, confronto numerico con il conto della 0.23.14); i nodi si attaccano anche al bordo delle forme, a squadra dall'ultimo nodo e, con Maiusc, dove la guida incontra il bordo; mai alle foto; griglia, Alt, gruppi, forme nascoste e pesanti, tempi; scheda d'aiuto nelle cinque lingue; guasti voluti")
    run_suite("test_v2315_linea_guide_bordi.py", "Guida e bordi dello strumento Linea, nell'interfaccia Banco", "banco")
    run_suite("test_v2315_lucio_schede.py", "0.23.15: le tre schede nuove di Lucio (spostare il test materiale, ripassare il contorno dopo il riempimento, linea dritta e attaccata al bordo) nelle tre lingue: domande vere, comandi citati che esistono e con il nome giusto in ogni lingua, parole senza senso; guasto voluto")
    run_suite("test_v2315_camera_testa_piani_piccoli.py", "0.23.15, issue #35 (piano 130 × 140): zona sicura per i movimenti automatici delle calibrazioni della testa (margine = $27 + 1 mm, almeno 1,5); griglia e centro scelti perché ogni puntino stia nella zona sicura e sul cartone (matrice di 6 piani × 3 camere × 9 partenze; piani grandi identici a prima); zone coperte riconosciute dai puntini che mancano in tutte le foto (dati veri del rapporto EAB4, puntini persi a caso, riflesso in una foto sola); nel simulatore il caso del rapporto con la sua camera e un pezzo che cambia luce: nessun punto comandato fuori dalla zona sicura; «Controlla» con una frase e un numero per prova, spostamenti dentro la zona sicura e fuori dalle zone coperte; guasti voluti")
    run_suite("test_v2315_catalogo.py", "0.23.15: sei laser nel catalogo chiesti con i rapporti del 9/12 (Artilume T1-P 7W con i valori della scheda vera e riconoscimento dalla riga «SC T1 P», Enjoywood CEL-E10 Pro 10W, Creality Falcon2 12W, AlgoLaser DIY KIT MK3 15W, Artilume U1 e Acmer K1 dalla sola pagina del produttore: si scelgono dall'elenco e non tolgono il riconoscimento ai modelli di prima): valori, fonti, note, punto del laser, macchine di prima riconosciute come prima, nota tradotta; guasti voluti")
    run_suite("test_v2315_contaore.py", "0.23.15, richiesta di Costanzo: ore di lavoro del laser per macchina (tempo dei lavori senza pause, laser acceso diviso in incisione, taglio e altro dal modo del livello) e promemoria di manutenzione. Divisione di un lavoro (caso a mano, conto indipendente, fermate, riprese, 200 lavori a caso), archivio (file rovinato, copia di riserva, valori senza senso, lavoro rimasto in corso, due finestre insieme), promemoria (soglia, Fatto, Più tardi), lavori veri sul simulatore confrontati con il laser acceso misurato sulla scheda (finito, Stop, pausa, ripresa, file G-code), promemoria mai durante il lavoro e avvio mai bloccato, finestra, menu, aiuto, rapporto, cinque lingue; guasti voluti")
    run_suite("test_v2315_contaore.py", "Ore di lavoro e promemoria, nell'interfaccia Banco", "banco")
    run_suite("test_v2315_tempo_ripresa.py", "0.23.15, rapporto 111C (Thor): dopo un riavvio del PC la ripresa di una foto mostrava «restante ~122 ore». Senza la stima riga per riga il ritmo si misura sulla seconda metà delle righe fatte (l'avvio non entra nel conto) e un numero molto sopra il calcolo scende senza il limite dei 4 secondi al secondo. Caso del rapporto con i suoi numeri, matrice coda × raffiche × avvio × ritmo (72 casi), righe di durata diversa, pausa, lavori piccoli, stima sbagliata di 20 volte, lavori normali identici a prima, lavoro vero interrotto, riaperto e ripreso sul simulatore; guasti voluti")
    run_suite("test_v2315_tempo_ripresa.py", "Tempo che manca alla ripresa, nell'interfaccia Banco", "banco")
    run_suite("test_v2315_ripresa_riavvio.py", "0.23.15: la ripresa fatta dopo aver chiuso e riaperto il programma (riavvio del PC) ha la stima riga per riga: anteprima del lavoro salvato ricalcolata, tratti incisione/taglio nella scheda del lavoro salvato per il contaore. Scheda (valida, vecchia, rovinata), lavoro vero interrotto e ripreso sul simulatore con il laser acceso misurato sulla scheda, interruzione + ripresa = lavoro intero, stesse righe mandate con e senza stima; guasti voluti")
    run_suite("test_v2315_ripresa_riavvio.py", "Ripresa dopo il riavvio, nell'interfaccia Banco", "banco")
    run_suite("test_v2315_rapporto_rete.py", "0.23.15: i dati della rete Wi-Fi non entrano nel rapporto per l'assistenza né in un profilo condiviso. diag.sanitize toglie il valore delle impostazioni di rete della scheda ($50–$59; GrblHAL $70–$79 e $300–$399) da riassunto, lettura di $$, copie della scheda, registro e diari, e il nome della rete dai messaggi; l'esportazione del profilo non le scrive e l'importazione le scarta. Le altre impostazioni restano; guasto voluto")
    run_suite("test_v2315_rapporto_rete.py", "Rete fuori dal rapporto, nell'interfaccia Banco", "banco")
    run_suite("test_v2315_mcp_piani.py", "0.23.15, collegamento con Claude (MCP): piani di lavoro e note del progetto. flc_plate (elenco, nuovo, scegli, rinomina, duplica, elimina solo con conferma se ha forme, mai l'ultimo né quello in incisione, sposta le forme su un altro piano); «plate» negli strumenti che lavorano sulle forme (chi scrive rende attivo il piano, chi legge no; la persona che cambia piano fra un comando e l'altro; il G-code del piano giusto riga per riga); flc_notes (leggi, aggiungi, sostituisci solo con replace); stato, risposte di prima invariate con un piano solo, schemi MCP allineati al programma, trascinamento in corso; guasti voluti")
    run_suite("test_v2315_mcp_piani.py", "Piani e note dal collegamento con Claude, nell'interfaccia Banco", "banco")
    run_suite("test_v2316_costi.py", "0.23.16, costi e preventivo del lavoro (universalecinema-boop, issue #38): calcoli al centesimo e 500 casi contro un conto indipendente, tempi uguali all'anteprima, pause di raffreddamento, archivio locale, preventivo nel progetto, nessun costo nel rapporto né nel profilo esportato, finestra, note, CSV; guasti voluti")
    run_suite("test_v2316_costi.py", "Costi e preventivo nell'interfaccia Banco", "banco")
    run_suite("test_v2316_raffreddamento_righe.py", "0.23.16, pause di raffreddamento nei pannelli: riga di sola lettura nel pannello Laser e nel Banco (spenta, accesa, cambiata, galvo, cambio di macchina, «Cambia…»), pause che restano contro una simulazione passo passo in tutti gli stati, «+ N pause» nel tempo che manca e nell'ora della fine; guasti voluti")
    run_suite("test_v2316_raffreddamento_righe.py", "Pause di raffreddamento nei pannelli, nell'interfaccia Banco", "banco")
    run_suite("test_v2316_sito_ricerca.py", "Il sito si fa trovare dai motori di ricerca (Ale): titolo e descrizione, indirizzo canonico, dati strutturati senza dati personali e senza valutazioni inventate, mappa del sito con solo pagine che esistono, indirizzi tutti coerenti; guasti messi apposta")
    run_suite("test_v2316_sito_veste.py", "La veste nuova del sito (Ale): struttura, file citati che esistono, niente caricato da altri siti, schermate nelle due lingue caricate solo quando servono, caratteri con licenza, movimento che si spegne, download sicuro, peso; guasti messi apposta")
    run_suite("test_v2316_contorno_stop.py", "0.23.16, Stefano Modena (Falcon): il Contorno si ferma quando si vuole. Nella Classica lo Stop del pannello Laser è attivo mentre la testa si muove o è ferma a metà anche fuori da un lavoro (contorno a laser spento e con il laser, jog, homing, pausa, porta), Avvia, Contorno e Verifica grigi intanto, Puntino e Lucciola sempre usabili; Stop a metà ferma la testa con il laser spento e senza righe rimaste; i tasti tornano come prima; guasti voluti")
    run_suite("test_v2316_contorno_stop.py", "Contorno che si ferma, nell'interfaccia Banco: «Contorno» diventa «Ferma» mentre la testa gira fuori da un lavoro", "banco")
    run_suite("test_v2316_lotto_1112.py", "0.23.16, rapporti dell'11/12: Testo variabile con un codice QR variabile; comandi scelti della barra su una riga loro quando la finestra è stretta; camera del piano nera o troppo piccola detta prima di calibrare, zona coperta dalla calibrazione scritta nello stato; Vettorizza con zoom, spostamento e «Solo una zona»; connessioni chiuse non toccate (ricevitore MakerHub e collegamento con Claude); catalogo TOOCAA L2, Longer Ray5 MiniS, Laservii M1s; traduzioni; guasti voluti")
    run_suite("test_v2316_lotto_1112.py", "Rapporti dell'11/12, nell'interfaccia Banco", "banco")
    run_suite("test_v2316_pausa_ferma.py", "0.23.16 (riesame): durante una pausa del lavoro nessuna riga del lavoro parte senza Riprendi; un comando mandato in pausa («Z su», console) passa davanti e parte subito; a Riprendi la testa spostata torna in X e Y a laser spento, il movimento in vigore torna quello di prima, la Z resta; pausa senza spostamenti senza righe in più; Stop in pausa; guasti voluti")
    run_suite("test_v2316_pausa_ferma.py", "Pausa che non riparte da sola, nell'interfaccia Banco", "banco")
    run_suite("test_v2316_menu_laser.py", "0.23.16 (Ale): menu Laser in sottomenu (Materiali, Livelli, Sicurezza, Telecamere, Ore costi e manutenzione, Configurazione della macchina): 18 righe invece di 31, comandi di ogni lavoro in vista nello stesso ordine, nessuna azione persa o doppia, scorciatoie agganciate alla finestra, ricerca dei comandi con il percorso nuovo, ogni percorso «Laser → …» scritto nel programma, in Lucio, nelle traduzioni, nel README e nella guida esiste nel menu vero; guasti voluti")
    run_suite("test_v2316_menu_laser.py", "Menu Laser in sottomenu, nell'interfaccia Banco", "banco")
    run_suite("test_v2316_raffreddamento.py", "0.23.16 (richiesta su YouTube): pause di raffreddamento nei lavori lunghi. Regolazioni della macchina (profili vecchi spenti, valori nei limiti, galvo escluso); stato del laser lungo le righe e punto sicuro (anche con $32=0); ripresa che rimette modo, potenza, movimento e aria senza accendere il laser fermo (modello delle regole di GRBL in modalità laser); sul simulatore: pausa in un punto sicuro, M5 S0 e M9, nessuna riga del lavoro in pausa, ripresa da sola, percorso inciso identico, la pausa non conta come riga; niente pausa a meno di 2 minuti dalla fine; comando in pausa = ripresa manuale; Stop in pausa; testa da parte e ritorno; finestra con il conto alla rovescia; guasti voluti")
    run_suite("test_v2316_raffreddamento.py", "Pause di raffreddamento, nell'interfaccia Banco", "banco")
    run_suite("test_v2316_raffreddamento_k40.py", "0.23.16 (riesame 2): le righe della pausa e della ripresa (G0 e G1 senza assi, S da sola, modo a potenza zero, ritorno in coordinate macchina) passano dal ponte della K40: «ok» per ognuna, nessun tratto bruciato, e dopo la ripresa la riga incisa brucia come prima (K40 finta)")
    run_suite("test_v2316_negativo_trasparente.py", "0.23.16, Giuseppe: la foto passata da «Prepara foto» tiene la trasparenza (sfondo trasparente o tolto, fuori dalla forma, bordo sfumato), così il negativo non incide più lo sfondo; matrice normale/negativo × punti/grigi; G-code identico per le foto piene e per le forme nette a negativo spento, tono per mm² uguale sul bordo sfumato; progetto salvato e riaperto; anteprima delle linee composta sul bianco; guasti voluti")
    run_suite("test_v2317_lotto_1212.py", "0.23.17, rapporti del 12/12: la finestra del Banco non si allarga più oltre lo schermo (pillola dello stato, nome del progetto e ricerca che si accorciano; larghezza minima fissa e sotto 1024 px in 6 lingue, stati, posizioni della testa, nomi lunghi, Officina); catalogo Elegoo Phecda 10W / 20W e AlgoLaser DIY KIT 5W / 10W; «Forse c'è già» trova la CNC 3018 scritta come marca e le marche staccate; sito; guasti voluti", "banco")
    run_suite("test_v2317_lotto_1212.py", "Rapporti del 12/12: catalogo e «Forse c'è già», nell'interfaccia Classica", "classica")
    run_suite("test_v2317_wifi_verifica.py", "0.23.17, I (rapporto FBC3): in Wi-Fi una riga arrivata rovinata durante la Verifica non blocca più il lavoro. Riga rifiutata nel registro; in rete, solo con error:1 o 2, la verifica si rifà una volta, una riga per volta; pulita → il lavoro parte a una riga per volta; stessa riga → errore vero; righe diverse → collegamento non affidabile e niente parte. Cavo: nessuna ripetizione e righe identiche; G55, Stop e Disconnetti a metà, risposte perse, «$C» rovinato, selezione cambiata; guasti messi apposta", "classica")
    run_suite("test_v2317_wifi_verifica.py", "Verifica in Wi-Fi con una riga rovinata, nell'interfaccia Banco", "banco")
    run_suite("test_v2317_vettorizza.py", "Vettorizza immagine, contorno fedele (Ale): bordo letto dentro il pixel, macchie tolte per area (i tratti sottili restano), spigoli veri a punta, poche curve adattate; scarto dal disegno vero, tratti sottili, nodi e incroci misurati su immagine sfumata, bianco/nero e JPEG a 1000 e 500 punti e confrontati con la 0.23.16; regolazioni, zona, inverti, senza numba, tempi, foto → vettori; guasti messi apposta", "classica")
    run_suite("test_v2317_vettorizza.py", "Lo stesso con la finestra «Vettorizza immagine» nel Banco", "banco")
    run_suite("test_v2318_vettorizza_zoom.py", "Vettorizza immagine, rotella che si blocca (rapporto 1C49): tracciato con la penna di 1 pixel, 12 scatti della rotella su un disegno con 3000 contorni anche a 40 volte, tracciato e foto che si vedono ancora; guasto messo apposta (penna da 1,4 come prima)")
    run_suite("test_v2318_k40_banco.py", "0.23.18 (rapporto C5A5, K40 nel Banco): «Collega una K40 (scheda M2 Nano)…» anche nel tasto destro su «Connetti» (Classica e Officina del Banco) e in «Cerca un comando»; guasto voluto")
    run_suite("test_v2318_k40_banco.py", "0.23.18 (rapporto C5A5, K40 nel Banco): «Collega una K40 (scheda M2 Nano)…» anche nel tasto destro su «Connetti» (Classica e Officina del Banco) e in «Cerca un comando»; guasto voluto (Banco)", "banco")
    run_suite("test_v2318_anteprima_penna.py", "0.23.18 (Ale): anteprima del lavoro con i tratti accesi a 1 pixel come piano e Vettorizza: penna, 12 scatti della rotella su 55 000 tratti curvi, tratti ancora visibili; guasto voluto (penna da 1,2)")
    run_suite("test_v2318_riferimento_tutto.py", "0.23.18 (Daniel, dima con le penne): spunta «Il punto vale per tutto il disegno, anche i livelli spenti»: spenta righe identiche; accesa, con la dima spenta ogni movimento = coordinate assolute − punto su tutto il disegno per i 9 punti, dalla testa e dall'origine; forme e livelli nascosti e livelli strumenti fuori; selezione; finestra e riuso; guasti voluti")
    run_suite("test_v2318_riferimento_tutto.py", "0.23.18 (Daniel, dima con le penne): spunta «Il punto vale per tutto il disegno, anche i livelli spenti»: spenta righe identiche; accesa, con la dima spenta ogni movimento = coordinate assolute − punto su tutto il disegno per i 9 punti, dalla testa e dall'origine; forme e livelli nascosti e livelli strumenti fuori; selezione; finestra e riuso; guasti voluti (Banco)", "banco")
    run_suite("test_v2318_materiali_modalita.py", "0.23.18 (Michele D.): nella libreria dei materiali la modalità conta: incisione a linea, riempimento e immagine sullo stesso materiale e spessore sono tre voci; elenco, titolo, Elimina, file vecchi, tabelle dei produttori, esporta/importa; guasto voluto")
    run_suite("test_v2318_materiali_modalita.py", "0.23.18 (Michele D.): nella libreria dei materiali la modalità conta: incisione a linea, riempimento e immagine sullo stesso materiale e spessore sono tre voci; elenco, titolo, Elimina, file vecchi, tabelle dei produttori, esporta/importa; guasto voluto (Banco)", "banco")
    run_suite("test_v2318_catalogo_kortek.py", "Genmitsu Kortek nel catalogo (richiesta EC21): dati e fonte della pagina ufficiale SainSmart, velocità più bassa fra quelle scritte, profilo pronto, marca Genmitsu → SainSmart; guasto messo apposta")
    run_suite("test_v2317_foto_doppio_clic_serie.py", "Doppio clic sulla foto = Prepara foto (anche ritagliata con una forma; testo, forme e gruppi come prima; foto bloccata no) e linguetta sul pulsante dello strumento di disegno usato in serie (Ale): gesti veri sul piano e sui pulsanti, colore dei pixel, guasti messi apposta", "classica")
    run_suite("test_v2317_foto_doppio_clic_serie.py", "Lo stesso nel Banco (pulsanti dell'isola)", "banco")
    run_suite("test_v2317_centine_k40.py", "Scultura 3D a strati con «Una fetta ogni … mm» (JP: centine di un'ala; uguale allo spessore = identico a prima) e avviso K40 per le linee oltre i 50 mm/s (Luca): calcolo, finestra, G-code identico, avviso che non blocca, guasti messi apposta", "classica")
    run_suite("test_v2317_natale.py", "Schermata d'avvio natalizia dal 1/12/2026 al 6/1/2027 (Ale): cappello sull'icona e neve sulle lettere, dal 7 gennaio torna da sola quella di sempre; date, immagine (fondo trasparente, orlo pulito, scritta ufficiale con la sola neve aggiunta), schermata disegnata identica fuori stagione e, in stagione, fuori da icona e cime delle lettere, immagine che manca o rovinata, guasti messi apposta", "classica")
    run_suite("test_v2317_natale.py", "Lo stesso avviando la prova come Banco (la schermata d'avvio non dipende dall'interfaccia)", "banco")
    run_suite("test_v2317_area_calibrazioni.py", "0.23.17, F (Stefano Modena, Falcon A1 Pro, rapporto 9317): area del profilo più grande della macchina. Oltre 5 mm in più su un asse nessuna calibrazione che muove la testa parte senza una scelta («Usa l'area di targa» / «Tengo la mia area», ricordata); fino a 5 mm i movimenti restano dentro la targa (posizioni misurate sul simulatore con finecorsa vero); allarme 1 durante la calibrazione → messaggio con la causa, niente salvato, laser spento; «$$» vuoto non fa più un profilo «letto dalla macchina»; guasti messi apposta", "classica")
    run_suite("test_v2317_area_calibrazioni.py", "Area del profilo più grande della macchina, nell'interfaccia Banco", "banco")
    run_suite("test_v2317_costi_disegno.py", "0.23.17, E (Ale): costi presi dal disegno. Pezzi contati (contorni chiusi da tagliare, fori e scritte esclusi), resa, watt alla presa stimati per i diodi (tabella dei produttori); segno auto/stimato, a mano che resta, ↺; preventivi e archivi della 0.23.16; «Mostra i pezzi»; G-code identico; monetina in basso a sinistra con clic vero; guasti messi apposta", "classica")
    run_suite("test_v2317_costi_disegno.py", "Costi presi dal disegno e monetina, nell'interfaccia Banco", "banco")
    run_suite("test_v2317_macro_esporta.py", "0.23.17, H (JP, issue #41): macro esportate e importate (.flcmacros). Andata e ritorno identica; file rovinati, grandi, di altro tipo o di versione futura; nomi doppi «(2)»; mai oltre 12; macro sbagliate scartate e nominate; laser e impostazioni chiedono conferma come prima; salvate solo con OK; niente alla macchina; guasti messi apposta", "classica")
    run_suite("test_v2317_macro_esporta.py", "Macro esportate e importate, nell'interfaccia Banco", "banco")
    run_suite("test_v2317_forse_ce_gia.py", "0.23.17, L (rapporti del 13/12): «Forse c'è già» con il punteggio senza ruoli. Catalogo intero che ritrova sé stesso in cinque modi di scrivere, casi veri riscritti, negativi (marca inventata, codice assente, solo potenza o marca), caratteri strani, caselle lunghissime, sotto i 5 ms; guasti messi apposta")
    run_suite("test_v2317_riga_avvio.py", "0.23.17, K1 (rapporto 9A10): riga «finestra aperta con» subito prima di win.show(): interfaccia usata davvero (anche il ripiego della guardia), schermi con misure e scala, Officina sul secondo monitor, pannelli ripristinati o no, Qt e piattaforma; niente dati personali; guasto messo apposta", "classica")
    run_suite("test_v2317_riga_avvio.py", "Riga d'avvio, con il Banco", "banco")
    run_suite("test_v2318_lucio_scheda.py", "0.23.18 (lotto 16/12, D): scheda di Lucio su come calibrare la camera del piano con il puntino e sulle misure della macchina, in italiano, inglese e tedesco; le schede vicine rispondono ancora alle loro domande; guasto messo apposta")
    run_suite("test_v2319_lucio_lotto_2212.py", "0.23.19 Lucio: sei schede nuove (strumento Misura, aprire un file ricevuto, risoluzione, velocità in mm/s, salvare il progetto, antivirus) e domande in più per otto schede che c'erano già, dalle domande rimaste senza risposta, nelle tre lingue di Lucio; guasto voluto")
    run_suite("test_v2318_camera_piccola.py", "0.23.18 (rapporto BCCA, Atomstack Hurricane): una telecamera letta a 160 × 120 non si tiene e non si ricorda: si provano gli altri modi e si tiene l'immagine più grande, anche quando si apre solo il modo ricordato; camere buone, nere e assenti come prima; guasti messi apposta")
    run_suite("test_v2318_banco_scala.py", "0.23.18 (K2, rapporti 9A10 e F057): dopo una chiusura del Banco all'avvio si riprova a gradini (senza disposizione salvata, poi senza Officina sul secondo monitor) prima della Classica; disposizione messa da parte e ripristinabile, segni vecchi, nessun ciclo, fascia e riga d'avvio, avvii veri con crash nativo mentre la finestra compare, guasti messi apposta", "classica")
    run_suite("test_v2318_banco_scala.py", "La scala del Banco, avviando la prova come Banco (senza gli avvii veri)", "banco")
    run_suite("test_v2318_parcheggio_testa.py", "0.23.18 (rapporto di Roberto C., 7DE2): il pulsante «dove si trova ora la testa» delle finestre di prova segue la macchina (aperta prima del collegamento, testa spostata); «A fine lavoro la testa va al parcheggio» nei tre modi di partenza e con gli assi invertiti (righe identiche al ritorno di sempre quando i punti coincidono, coordinate macchina calcolate a parte), niente movimento con rotativo, galvo o senza parcheggio; i lavori di prova finiscono al parcheggio o vicino a casa, non più nel punto 0,0; guasti messi apposta")
    run_suite("test_v2318_parcheggio_testa.py", "0.23.18 (rapporto di Roberto C., 7DE2): il pulsante «dove si trova ora la testa» delle finestre di prova segue la macchina (aperta prima del collegamento, testa spostata); «A fine lavoro la testa va al parcheggio» nei tre modi di partenza e con gli assi invertiti (righe identiche al ritorno di sempre quando i punti coincidono, coordinate macchina calcolate a parte), niente movimento con rotativo, galvo o senza parcheggio; i lavori di prova finiscono al parcheggio o vicino a casa, non più nel punto 0,0; guasti messi apposta (Banco)", "banco")
    run_suite("test_v2318_laser_nuovo_etichetta.py", "0.23.18 (lotto 15/12, punto 3): richiesta «Laser nuovo»: avviso quando si copia la scritta di sicurezza dell'etichetta (mai nei nomi del catalogo), modelli con la stessa area letta dalla scheda (prima la marca scritta), domanda prima di mandare se forse c'è già; guasti messi apposta")
    run_suite("test_v2318_laser_nuovo_etichetta.py", "0.23.18 (lotto 15/12, punto 3): richiesta «Laser nuovo»: avviso quando si copia la scritta di sicurezza dell'etichetta (mai nei nomi del catalogo), modelli con la stessa area letta dalla scheda (prima la marca scritta), domanda prima di mandare se forse c'è già; guasti messi apposta (Banco)", "banco")
    run_suite("test_v2318_livello_materiale.py", "0.23.18: il livello ricorda il materiale applicato (nome, operazione, spessore): G-code identico, nel file solo se c'è, file rovinati, Annulla, niente nei livelli dei progetti nuovi; il preventivo propone il materiale dei livelli di taglio con il prezzo già usato; guasti messi apposta")
    run_suite("test_v2318_livello_materiale.py", "0.23.18: il livello ricorda il materiale applicato (nome, operazione, spessore): G-code identico, nel file solo se c'è, file rovinati, Annulla, niente nei livelli dei progetti nuovi; il preventivo propone il materiale dei livelli di taglio con il prezzo già usato; guasti messi apposta (Banco)", "banco")
    run_suite("test_v2318_spostamenti_veloci.py", "0.23.18 (rapporto 03E9): consiglio al collegamento quando la scheda fa gli spostamenti a vuoto molto più veloci del modello del catalogo (3 volte e almeno 15 000 mm/min), una volta per scheda, mai sopra un altro avviso, pulsante che accende gli spostamenti lenti; tutti i modelli del catalogo alla loro velocità senza consiglio; guasti messi apposta")
    run_suite("test_v2318_spostamenti_veloci.py", "0.23.18 (rapporto 03E9): consiglio al collegamento quando la scheda fa gli spostamenti a vuoto molto più veloci del modello del catalogo (3 volte e almeno 15 000 mm/min), una volta per scheda, mai sopra un altro avviso, pulsante che accende gli spostamenti lenti; tutti i modelli del catalogo alla loro velocità senza consiglio; guasti messi apposta (Banco)", "banco")
    run_suite("test_v2318_costi_due_finestre.py", "0.23.18 (avanzo della 0.23.16): costi.json con due finestre di FLC aperte: ogni modifica rilegge il file e ci aggiunge la sua (materiali, macchine e generali dell'altra finestra non si perdono), la finestra dei costi riaperta rilegge se il file è cambiato, file cancellato o rovinato fra due scritture senza perdere la copia di riserva buona, tetto dei materiali; guasti messi apposta")
    run_suite("test_v2318_riuso.py", "0.23.18 (Deborah; proposta approvata il 16/12): riuso del lavoro già preparato quando niente è cambiato (Contorno, Anteprima, Verifica, Avvio): impronta di disegno, livelli, foto, piano attivo, profilo, opzioni, testo variabile, curve dei materiali, lingua e caratteri, con i campi presi in automatico; mai riuso con data e ora o con un dato di tipo sconosciuto; copie indipendenti; matrice dei cambiamenti fatti di nascosto e 300 sequenze a caso contro il lavoro preparato da zero; annullamento, memoria finita, dato cambiato mentre si prepara; interruttore nelle Preferenze; tempi; guasti messi apposta")
    run_suite("test_v2318_riuso.py", "0.23.18 (Deborah; proposta approvata il 16/12): riuso del lavoro già preparato quando niente è cambiato (Contorno, Anteprima, Verifica, Avvio): impronta di disegno, livelli, foto, piano attivo, profilo, opzioni, testo variabile, curve dei materiali, lingua e caratteri, con i campi presi in automatico; mai riuso con data e ora o con un dato di tipo sconosciuto; copie indipendenti; matrice dei cambiamenti fatti di nascosto e 300 sequenze a caso contro il lavoro preparato da zero; annullamento, memoria finita, dato cambiato mentre si prepara; interruttore nelle Preferenze; tempi; guasti messi apposta (Banco)", "banco")
    run_suite("test_v2318_riesame_f.py", "0.23.18 (riesame della F, punti 5–9 e 11): foto a mosaico, partenza della calibrazione completa e parcheggio salvato restano nella zona sicura delle calibrazioni (numeri del riesame: A1 Pro a 300 × 300, Ray5 Mini con 4 mm in più), con un profilo giusto niente cambia; allarme 1 mentre si incide un disco o seguito dal riavvio della scheda: esce la spiegazione dell'area; messaggio senza «dischi» nelle procedure che non incidono; guasti messi apposta")
    run_suite("test_v2318_rapporti_1612_sera.py", "0.23.18 (rapporti B945 e 2B0F del 16/12): il comando Contorno di menu, scorciatoia e barra personalizzata fa come il pulsante del pannello Laser (con il puntino se è scelto), K40 sempre a laser spento; «Separa» su un contorno con i pezzi dentro dice di usare Scomponi, gli altri casi come prima; guasti messi apposta")
    run_suite("test_v2318_rapporti_1612_sera.py", "0.23.18 (rapporti B945 e 2B0F del 16/12): il comando Contorno di menu, scorciatoia e barra personalizzata fa come il pulsante del pannello Laser (con il puntino se è scelto), K40 sempre a laser spento; «Separa» su un contorno con i pezzi dentro dice di usare Scomponi, gli altri casi come prima; guasti messi apposta (Banco)", "banco")
    run_suite("test_v2318_calibra_assi_conti.py", "0.23.18 «Calibra gli assi», i conti (la finestra non c'è ancora): distanza di prova, incertezza di righello e calibro, niente modifica sotto l'incertezza, seconda misura oltre il 2 %, errori grandi con la causa probabile, CoreXY, riga per la scheda e rilettura, segni; 2000 macchine a caso; guasti messi apposta")
    run_suite("test_v2318_catalogo.py", "0.23.18 catalogo (richieste del 14–16/12): LUNYEE 4040 dalla pagina ufficiale, solo elenco, «Forse c'è già», sito; nessuna voce per le richieste senza fonte ufficiale")
    run_suite("test_v2318_frecce_bordi.py", "0.23.18 (Falcon A1 di Roberto C., freccia oltre lo 0 e riavvio): dopo l'homing i passi delle frecce restano dentro il piano, un aiuto unico per croce, tastiera, Stampa e taglia e telefono; matrice di 5120 casi con la riga $J= vera (angoli, coordinate negative, rotazioni), clic veloci con la posizione in ritardo, senza homing, K40, galvo e rotativo identici; guasti voluti")
    run_suite("test_v2318_frecce_bordi.py", "0.23.18 (Falcon A1 di Roberto C., freccia oltre lo 0 e riavvio): dopo l'homing i passi delle frecce restano dentro il piano, un aiuto unico per croce, tastiera, Stampa e taglia e telefono; matrice di 5120 casi con la riga $J= vera (angoli, coordinate negative, rotazioni), clic veloci con la posizione in ritardo, senza homing, K40, galvo e rotativo identici; guasti voluti (Banco)", "banco")
    run_suite("test_v2318_riavvio_homing.py", "0.23.18 (rapporto 7DE2, Falcon A1): dopo un riavvio non chiesto della scheda Contorno e Avvio dalle coordinate della macchina chiedono l'homing (pulsante «Homing»); Stop, homing, collegamento nuovo, profilo senza homing e partenza dalla testa invariati; guasti voluti")
    run_suite("test_v2318_riavvio_homing.py", "0.23.18 (rapporto 7DE2, Falcon A1): dopo un riavvio non chiesto della scheda Contorno e Avvio dalle coordinate della macchina chiedono l'homing (pulsante «Homing»); Stop, homing, collegamento nuovo, profilo senza homing e partenza dalla testa invariati; guasti voluti (Banco)", "banco")
    run_suite("test_v2318_creality_calibrazione.py", "0.23.18: promemoria nella calibrazione delle telecamere per Falcon A1 e A1 Pro (modello o scheda letta), area del modello con il pulsante della scheda Macchina, testi tradotti, procedura invariata; guasti voluti")
    run_suite("test_v2318_creality_calibrazione.py", "0.23.18: promemoria nella calibrazione delle telecamere per Falcon A1 e A1 Pro (modello o scheda letta), area del modello con il pulsante della scheda Macchina, testi tradotti, procedura invariata; guasti voluti (Banco)", "banco")
    run_suite("test_v2318_materiali_esporta.py", "0.23.18 esporta e importa la libreria dei materiali (richiesta di un utente): controllo di ogni voce, file rovinati, aggiungi / sostituisci / doppioni, copia prima di scrivere e ripristino, materiali imparati, formato di materials.json invariato; guasti messi apposta")
    run_suite("test_v2318_materiali_esporta.py", "0.23.18 esporta e importa la libreria dei materiali (richiesta di un utente): controllo di ogni voce, file rovinati, aggiungi / sostituisci / doppioni, copia prima di scrivere e ripristino, materiali imparati, formato di materials.json invariato; guasti messi apposta (Banco)", "banco")
    run_suite("test_v2318_miei_siti.py", "0.23.18 «I miei siti» (proposta di universalecinema-boop): solo https, voci e file controllati, sorveglianza dei download a tempo (file nuovi, completi, importabili), fascia «Importa» senza importazioni da sole, allarme non coperto, menu e «Cerca un comando», niente nel rapporto; guasti messi apposta")
    run_suite("test_v2318_miei_siti.py", "0.23.18 «I miei siti» (proposta di universalecinema-boop): solo https, voci e file controllati, sorveglianza dei download a tempo (file nuovi, completi, importabili), fascia «Importa» senza importazioni da sole, allarme non coperto, menu e «Cerca un comando», niente nel rapporto; guasti messi apposta (Banco)", "banco")
    run_suite("test_v2318_polacco.py", "0.23.18: polacco (traduzione di pawliklk-cmyk): catalogo con le stesse voci delle altre lingue, segnaposto e tag HTML uguali all'originale, nomi corti sotto le icone, data in lettere, virgola decimale, «Unisci nodi» e «Collega nodi» con nomi diversi; guasto messo apposta")
    run_suite("test_v2319_russo.py", "0.23.19: russo (traduzione di Halantar-git): catalogo con le stesse voci delle altre lingue, segnaposto, tag e a capo uguali all'originale, comandi diversi con nomi diversi, pulsanti citati nei testi con lo stesso nome, nomi corti sotto le icone, data in lettere, virgola decimale; due guasti messi apposta")
    run_suite("test_v2319_rapporti.py", "0.23.19: rapporti 17-18/12: angolo di un gruppo applicato due volte uscendo dal campo (1BAA), anteprima del Contorno che restava accesa (4C49), calibrazione con la webcam del portatile (EF6B); guasti messi apposta")
    run_suite("test_v2319_rapporti.py", "0.23.19: rapporti 17-18/12 nell'interfaccia Banco", "banco")
    run_suite("test_v2319_catalogo_swift_mini.py", "0.23.19: Atomstack Swift Mini nel catalogo e riconosciuta dalla scheda vera (734A)")
    run_suite("test_v2319_mcp_spento.py", "0.23.19: avvio senza il collegamento con Claude (MCP), spento di serie: si accende da «Collega a Claude», chi l'usava già lo trova acceso e gli si chiede una volta, il server MCP non riapre FreeLaserCut se è spento")
    run_suite("test_v2319_calibra_assi.py", "0.23.19: Calibra gli assi: lavoro dei segni, misura sul simulatore con la meccanica vera, scrittura di $100/$101 con rilettura e homing, ritorno ai valori di prima, struttura CoreXY, guasti")
    run_suite("test_v2319_calibra_assi.py", "0.23.19: Calibra gli assi nell'interfaccia Banco", "banco")
    run_suite("test_v2319_lotto_1912.py", "0.23.19: lotto 19/12: anteprima dei toni di grigio veloce con cento nomi in tracciato (3C75), iKier K1 Pro 24W e Acmer P1 S Pro 6W nel catalogo")
    run_suite("test_v2318_nodi_barra.py", "0.23.18 (Ale, 16/12): barretta dei comandi dei nodi sul pulsante Nodi (compare al passaggio, puntina, comandi grigi con il perché, blocco durante l'incisione nel Banco); comandi nuovi «Togli le maniglie», «Maniglie simmetriche», «Rendi curvo il tratto»; comandi dei tratti fra i nodi selezionati; «Nodo ad angolo» su un nodo morbido ora resta; un Annulla per comando, forme invariate al micron; guasti messi apposta")
    run_suite("test_v2318_nodi_barra.py", "0.23.18 (Ale, 16/12): barretta dei comandi dei nodi sul pulsante Nodi (compare al passaggio, puntina, comandi grigi con il perché, blocco durante l'incisione nel Banco); comandi nuovi «Togli le maniglie», «Maniglie simmetriche», «Rendi curvo il tratto»; comandi dei tratti fra i nodi selezionati; «Nodo ad angolo» su un nodo morbido ora resta; un Annulla per comando, forme invariate al micron; guasti messi apposta (Banco)", "banco")
    run_suite("test_v2317_lucio_schede.py", "0.23.17: sei schede nuove di Lucio (doppio clic sulla foto, centine della Scultura 3D, K40 con le linee veloci, macro su un altro computer, costi dal disegno e monetina, calibrazione contro il finecorsa) nelle tre lingue; guasto messo apposta")
    run_suite("test_v2317_area_riesame.py", "0.23.17, F dopo il riesame: «Usa X × Y» regge alle riletture di «$$» (anche quella che la calibrazione fa da sola con i motori alimentati da fermi) e l'area resta ferma durante una procedura; «Allinea con la camera della testa» passa dal cancello e resta nella zona sicura (posizioni misurate sul simulatore con finecorsa vero); profilo rinominato che tiene il modello riconosciuto; parcheggio delle prove di materiale senza domanda e senza spostamento se l'area è in eccesso; guasti messi apposta", "classica")
    run_suite("test_v2317_area_riesame.py", "F dopo il riesame, nell'interfaccia Banco", "banco")
    run_suite("test_v2319_autocal_testa.py", "0.23.19 Autocalibrazione, prima fase («Calibra adesso»): camera finta in tre dimensioni con testa e braccio alti sul piano; la testa trovata in ogni foto, modello grossolano (centimetri) ma regolare; camera girata, specchiata, inclinata, con la lente, bassa; il primo lavoro affina (≤ 0,6 mm, ≤ 1 mm con camera a bassa risoluzione); camera sbagliata, montata sulla testa, troppo vicina, qualcuno davanti, testa nera su nido d'ape; guasti voluti")
    run_suite("test_v2319_autocal_lavori.py", "0.23.19 Autocalibrazione della telecamera dall'alto dai lavori fatti, i conti: foto finte da una camera nota con lente, testa nelle foto, rumore; camera urtata ritrovata tenendo la lente (anche di 60 px), scarto per zona uguale a quello vero, lavori piccoli, riempimenti, calibrazione già buona; da zero con disegno non simmetrico e rifiuto dei disegni simmetrici; foto che non vanno (luce, camera mossa, niente segni, disegno sbagliato, pezzi mancanti); braccio e testa (scuri o chiari) sopra il disegno in una delle due foto, con la loro ombra: riconosciuti e lasciati fuori, parte coperta detta, niente proposta se coprono troppo; banco vero (legno bianco pieno, righe deboli viste a tratti, esposizione della camera che cambia fra le due foto; disegno sparso attorno al nido d'ape che luccica); «Usa questa» e «Riprendi»; registro solo numeri; guasti messi apposta")
    run_suite("test_v2319_autocal_finestra.py", "0.23.19 Autocalibrazione nel programma vero (per tutti, spenta di serie): voce prima in Laser → Telecamere, finestra con la spunta in cima e la spiegazione, telecamera mai calibrata (non misura, lo dice), «va già bene» con scarto sotto 0,5 mm; simulatore e camera virtuale, calibrazione urtata, finestra a fine lavoro con scarto e proposta più precisa, file intatto finché non si preme, «Usa questa» e «Riprendi» avanti e indietro, registro e foto dell'ultima misura, G-code e righe mandate identici con la funzione accesa e spenta, niente con Stop o funzioni bloccate; foto di dopo solo a macchina ferma, avviso all'avvio (misurato o perché no), braccio dell'asse X sopra il disegno; guasti voluti")
    run_suite("test_v2319_autocal_finestra.py", "0.23.19 Autocalibrazione nel programma vero, nell'interfaccia Banco", "banco")
    run_suite("test_v2319_autocal_storia.py", "0.23.19 Autocalibrazione della telecamera, storia delle calibrazioni: «Torna alla calibrazione precedente» / «Recupera la calibrazione successiva», «Scegli una calibrazione…», limite delle voci, guasti nella cartella della storia.")
    run_suite("test_v2319_autocal_reticolo.py", "0.23.19 Autocalibrazione della telecamera, reticolato della calibrazione: correzioni locali su una griglia del piano con la loro precisione; una zona già precisa non si sposta per un lavoro piccolo lontano (freno), misure che si sommano, zona spostata di molto (conflitto) segnalata; quando la correzione entra da sola; file vecchi identici; guasti voluti")
    run_suite("test_v2319_test_passate.py", "0.23.19 test materiale con le passate che cambiano a ogni riga: numeri delle righe, ripetizioni e ordine nel G-code, finestra, lingue; guasti")
    run_suite("test_v2319_test_passate.py", "0.23.19 test materiale con le passate che cambiano a ogni riga: numeri delle righe, ripetizioni e ordine nel G-code, finestra, lingue; guasti, nell'interfaccia Banco", "banco")
    run_suite("test_v2319_riempimento_veloce.py", "0.23.19 anteprima dei riempimenti: la zona riempita sul piano si rifà solo quando cambia il disegno (velocità e potenza non la toccano), sempre uguale a quella calcolata da capo; guasti voluti")
    run_suite("test_v2319_riempimento_veloce.py", "0.23.19 anteprima dei riempimenti: la zona riempita si rifà solo quando cambia il disegno, nell'interfaccia Banco", "banco")
    run_suite("test_v2319_barra_compatta.py", "0.23.19 barra in basso: numeri su due righe con nome e valore (i più lunghi si leggono interi, niente si sovrappone né si sposta), messaggi lunghi che vanno a capo e scorrono a ciclo; guasti voluti")
    run_suite("test_v2319_barra_compatta.py", "0.23.19 barra in basso compatta e messaggi che scorrono, nell'interfaccia Banco", "banco")
    run_suite("test_v2319_autocal_clic.py", "0.23.19 Autocalibrazione della telecamera, «Calibra con i clic»: la testa va in cinque punti a laser spento e la persona la indica nella foto (laser mai acceso, homing, «Qui non si vede», «Ferma», clic che non tornano rifatti senza muovere la testa, primo lavoro preciso, conti con i clic veri); guasti voluti")
    run_suite("test_v2319_autocal_clic.py", "0.23.19 Autocalibrazione della telecamera, «Calibra con i clic», nell'interfaccia Banco", "banco")
    run_suite("test_v2319_autocal_riesame.py", "0.23.19 Autocalibrazione della telecamera, riesame delle strade della prima calibrazione: pulsanti veri, una procedura per volta in tutto il programma, «Ferma» che frena subito, imprevisti (telecamera senza foto, macchina scollegata), finestre del clic distrutte subito")
    run_suite("test_v2319_autocal_riesame.py", "0.23.19 Autocalibrazione della telecamera, riesame, nell'interfaccia Banco", "banco")
    run_suite("test_v2319_autocal_accesa.py", "0.23.19 Autocalibrazione della telecamera sempre accesa: che cosa si fa dopo ogni misura (entra, va bene, zero non certo, spessore, decidi), finestra solo quando c'è da decidere, calibrazione a mano con le maniglie, domanda sullo spessore e altezza ricavata, precisione e ultime misure; guasti voluti")
    run_suite("test_v2319_autocal_accesa.py", "0.23.19 Autocalibrazione della telecamera sempre accesa, nell'interfaccia Banco", "banco")
    run_suite("test_v2319_autocal_figure.py", "0.23.19 Autocalibrazione, il disegno ritrovato dalle righe che si vedono: foto di prima buia e di dopo bianca, calibrazione di partenza sbagliata del 20 %, ruotata o spostata, figure mancanti, righe deboli su bianco pieno; errore in mm con la verità nota, sul lavoro e sul resto del piano; disegni che non c'entrano, specchiati o niente inciso rifiutati; lavori piccolissimi che non peggiorano il resto; guasto messo apposta")
    run_suite("test_v2319_autocal_mano.py", "0.23.19 Calibrazione della telecamera del piano, i conti: maniglie, spessore del pezzo e altezza della telecamera su una camera 3D nota, disegno su bianco pieno; guasti voluti")
    run_suite("test_v2319_memoria.py", "0.23.19 (in prova) Riordino della memoria solo nel filo della finestra: le finestre chiuse non si distruggono mai da un filo secondario, la memoria non cresce, si attiva solo con le funzioni in prova; guasto voluto")
    run_suite("test_v2319_novita_evidenza.py", "0.23.19 la funzione principale della versione in evidenza («★» nel CHANGELOG): lettore, riga della finestra Novità (stella, grassetto, cornice, già aperta), titolo tradotto, note della finestra di aggiornamento; scheda di Lucio «Autocalibrazione» in tre lingue; guasti voluti")
    run_suite("test_mappa.py", "0.25.0 mappa del codice (ARCHITETTURA.md) completa e strumento d'impatto (tools/impatto.py): ogni modulo citato, niente file inventati; guasti messi apposta")
    run_suite("test_v240_frecce_blocco.py", "0.25.0 (rapporto di MicheleM): frecce della testa che si bloccavano: una frenata sola per ogni movimento e mai prima della risposta della scheda, frecce tenute premute, clic veloci, Contorno, joystick; avviso e pulsante «Sblocca» se la scheda non risponde; guasti voluti")
    run_suite("test_v240_frecce_blocco.py", "0.25.0 (rapporto di MicheleM): frecce della testa che si bloccavano: una frenata sola per ogni movimento e mai prima della risposta della scheda, frecce tenute premute, clic veloci, Contorno, joystick; avviso e pulsante «Sblocca» se la scheda non risponde; guasti voluti (Banco)", "banco")
    run_suite("test_v240_area_scheda.py", "0.25.0 (Roberto C.): area del profilo più grande della corsa dichiarata dalla scheda: domanda prima di Contorno, Avvio, ripresa, parcheggio e calibrazioni, «Tengo la mia» ricordata finché la scheda non cambia, frecce dentro la corsa; coperchio aperto riconosciuto prima di partire; guasti voluti")
    run_suite("test_v240_area_scheda.py", "0.25.0 (Roberto C.): area del profilo più grande della corsa dichiarata dalla scheda: domanda prima di Contorno, Avvio, ripresa, parcheggio e calibrazioni, «Tengo la mia» ricordata finché la scheda non cambia, frecce dentro la corsa; coperchio aperto riconosciuto prima di partire; guasti voluti (Banco)", "banco")
    run_suite("test_v240_ripresa.py", "0.25.0 (Deborah): dopo lo Stop l'avviso con «Riprendi» compare subito, Avvia sullo stesso disegno chiede se riprendere, ripresa dalla riga che la testa stava eseguendo senza tratti saltati anche con 127 movimenti in coda, dopo la chiusura del programma, messaggio sul cavo; guasti voluti")
    run_suite("test_v240_ripresa.py", "0.25.0 (Deborah): dopo lo Stop l'avviso con «Riprendi» compare subito, Avvia sullo stesso disegno chiede se riprendere, ripresa dalla riga che la testa stava eseguendo senza tratti saltati anche con 127 movimenti in coda, dopo la chiusura del programma, messaggio sul cavo; guasti voluti (Banco)", "banco")
    run_suite("test_v240_piani_ordine.py", "0.25.0 (Ale): i piani di lavoro si spostano trascinando la linguetta o il piano nella vista d'insieme: ordine, nomi, piano aperto e in incisione, Annulla, file, G-code identico, mouse vero; guasti voluti")
    run_suite("test_v240_piani_ordine.py", "0.25.0 (Ale): i piani di lavoro si spostano trascinando la linguetta o il piano nella vista d'insieme: ordine, nomi, piano aperto e in incisione, Annulla, file, G-code identico, mouse vero; guasti voluti (Banco)", "banco")
    run_suite("test_v240_riavvio_scheda.py", "0.25.0 (rapporto 625F, Acmer S2 PRO): riavvio della scheda riconosciuto anche se non saluta con «Grbl» e quando va in errore dopo lo Stop: posizione persa, lavoro mai dato per completato, Contorno, Avvio e ripresa chiedono l'homing; Acmer S2 Pro e AlgoLaser Pixi nel catalogo; guasti voluti")
    run_suite("test_v240_riavvio_scheda.py", "0.25.0 (rapporto 625F, Acmer S2 PRO): riavvio della scheda riconosciuto anche se non saluta con «Grbl» e quando va in errore dopo lo Stop: posizione persa, lavoro mai dato per completato, Contorno, Avvio e ripresa chiedono l'homing; Acmer S2 Pro e AlgoLaser Pixi nel catalogo; guasti voluti (Banco)", "banco")
    run_suite("test_v240_telefono_rifiuti.py", "0.25.0: una richiesta del telefono rifiutata riceve sempre il motivo, anche con una foto grande, e la connessione non cade; tetto a ciò che si legge; guasto voluto")
    run_suite("test_v240_permesso_macchina.py", "0.25.0: dal collegamento MCP i comandi della macchina sono un permesso a parte, con conferma sullo schermo; pausa e stop sempre; codici d'errore; guasti voluti")
    run_suite("test_v240_permesso_macchina.py", "0.25.0: permesso per la macchina, interfaccia Banco", "banco")
    run_suite("test_v240_assi_segno.py", "0.25.0 (#46): un asse in positivo e l'altro in negativo: riconoscimento, 64 casi di conti, homing, movimenti e lavoro sul simulatore; guasto voluto")
    run_suite("test_v240_assi_segno.py", "0.25.0 (#46): assi con segno diverso, interfaccia Banco", "banco")
    run_suite("test_v240_senza_homing.py", "0.25.0 (#47): calibrare la telecamera senza homing: rifiuto riconosciuto, conferma dello 0, giro di prova a passi crescenti e a laser spento, fermata e allarme; guasti voluti")
    run_suite("test_v240_senza_homing.py", "0.25.0 (#47): calibrazione senza homing, interfaccia Banco", "banco")
    run_suite("test_v251_camera_testa.py", "0.25.1: camera della testa: telecamera ferma che si riapre da sola, foto a mosaico che si ferma, disegno sul video più leggero, autocalibrazione con l'ultimo lavoro (in prova) su foto finte e sul simulatore; guasti voluti")
    run_suite("test_v251_camera_testa.py", "0.25.1: camera della testa, interfaccia Banco", "banco")
    run_suite("test_v251_barra_banco.py", "Banco (rinosp, 48): barra delle misure spostata e allargata con il mouse, freccetta intera, spazio per la barra di scorrimento")
    run_suite("test_v251_rapporti.py", "0.25.1: telecamera letta alla risoluzione più alta che dà (iCAM, Falcon), senza toccare chi è calibrato; allarmi ed errori di grblHAL e FluidNC; permesso della macchina in memoria e disegno fermo durante la domanda; puntatore rosso; forme doppie prima dell'avvio; Forbici con Ctrl; catalogo; segno del kerf; guasti voluti")
    run_suite("test_v251_rapporti.py", "0.25.1: rapporti di fine dicembre, interfaccia Banco", "banco")
    run_suite("test_v252_partenza_lenta.py", "0.25.2: passi persi negli spostamenti veloci (Evoluzione2, Alberto): macchine nuove con l'avvicinamento lento, ripresa e «Parti da qui» alla velocità scelta, avviso al primo avvio, Lucio; «Riconosci la macchina» che non cancella zone vietate e scelte della persona; guasti voluti")
    run_suite("test_v252_partenza_lenta.py", "0.25.2: avvicinamento lento, interfaccia Banco", "banco")
    run_suite("test_v252_nodi_annulla.py", "0.25.2: Annulla e Ripeti con lo strumento Nodi (rapporto 804A): i nodi disegnati sono quelli del documento, la scelta resta e le frecce funzionano subito; guasti voluti")
    run_suite("test_v252_nodi_annulla.py", "0.25.2: Annulla con i nodi, interfaccia Banco", "banco")
    run_suite("test_v252_quota.py", "Disegno, 1.0: strumento Quota (righello con il lucchetto): due clic o trascinamento, da che bordi si misura, oggetto bloccato, rifiuti con il motivo, pulsante dei due righelli; guasti voluti")
    run_suite("test_v252_quota.py", "Disegno, 1.0: strumento Quota, interfaccia Banco", "banco")
    run_suite("test_v252_verso_1_0.py", "1.0: avvertenze da accettare con due caselle, occhiali giusti per ogni laser, Puntino e Lucciola spenti con raggio invisibile, avviso della potenza costante, ritorni lenti, Release solo con le prove verdi, pagine del sito; guasti voluti")
    run_suite("test_v252_verso_1_0.py", "1.0: sicurezza e responsabilità, interfaccia Banco", "banco")
    run_suite("test_v252_camere_testa.py", "1.0: camera della testa, «Affina con l'ultimo lavoro» con 16 telecamere molto diverse (risoluzione, campo, verso, lente), foto simulate; guasto voluto")
    run_suite("test_v252_risoluzione.py", "1.0: risoluzione delle telecamere (Falcon A1 2CDA, UCB EA2A): la ricerca non passa a un'immagine che taglia il piano, finestra con le foto a confronto, scelta ricordata, camera della testa, calibrazione di un'altra misura non usata; allarme del sensore di fiamma (Longer 5570); guasti voluti")
    run_suite("test_v252_risoluzione.py", "1.0: risoluzione delle telecamere, interfaccia Banco", "banco")
    run_suite("test_v252_tempo_in_coda.py", "1.0 (Schivo): tempo che manca dopo una ripresa: le righe ancora nella coda della scheda non sono fatte; code da 15 a 127 posti, tagli lunghi, foto, macchine più lente o più veloci della stima; guasto voluto")
    run_suite("test_v252_tempo_in_coda.py", "1.0: tempo che manca dopo una ripresa, interfaccia Banco", "banco")
    run_suite("test_v252_nesting_bordo.py", "Disegno, 1.0 (Michele): nesting automatico per tentativi: rettangolo su misura ricordato, bordo del foglio su T1, «Disponi di nuovo» che riparte dai pezzi originali; guasto voluto")
    run_suite("test_v252_nesting_bordo.py", "Disegno, 1.0: nesting automatico per tentativi, interfaccia Banco", "banco")
    run_suite("test_v252_giri_prudenti.py", "Telecamera, 1.0 (evoluzione2): calibrazioni con movimenti prudenti: velocità sotto controllo e mai G0, margine dai bordi scelto, posizione persa riconosciuta presto e distinta da un bordo vero, niente «Riprendi» per un disco; guasti voluti")
    run_suite("test_v252_giri_prudenti.py", "Telecamera, 1.0: movimenti prudenti, interfaccia Banco", "banco")
    run_suite("test_v240_kerf.py", "0.25.0: Test del kerf (in prova): conti, lavoro uguale a un quadrato disegnato a mano, taglio simulato e pezzo che esce a misura; guasti voluti")
    run_suite("test_v240_kerf.py", "0.25.0: Test del kerf, interfaccia Banco", "banco")
    run_suite("test_v240_foto_insieme.py", "0.25.0 (Evoluzione2): foto dello stesso livello con le righe in comune: stessi punti e stessa potenza, di serie niente cambia; guasti voluti")
    run_suite("test_v240_foto_insieme.py", "0.25.0: foto con le righe in comune, interfaccia Banco", "banco")
    run_suite("test_v240_nodi_posizione.py", "0.25.0 (Evoluzione2): nodi con le frecce e con X e Y; linea con Maiusc ferma sul nodo; guasto voluto")
    run_suite("test_v240_nodi_posizione.py", "0.25.0: nodi con le frecce e con X e Y, interfaccia Banco", "banco")
    run_suite("test_v240_piccole_cose.py", "0.25.0: freccette dell'1 %, anteprima delle prove dove verranno incise, proprietà che non escono dal pannello; guasto voluto")
    run_suite("test_v240_piccole_cose.py", "0.25.0: piccole cose, interfaccia Banco", "banco")
    run_suite("test_v250_galleria_anteprime.py", "Galleria, l'anteprima già vista di un lavoro resta sul computer (0.25.0, Ale): si scaricano solo le nuove (tetto di peso e numero, file rovinati o vecchi non usati, «I miei lavori» esclusi); guasto voluto")
    run_suite("test_v250_galleria_anteprime.py", "0.25.0: anteprime della Galleria tenute, interfaccia Banco", "banco")
    run_suite("test_v240_svg_foto_girata.py", "0.25.0 (Evoluzione2): una foto girata, specchiata o inclinata si salva in SVG e si riapre com'è, anche da file di altri programmi; foto dritte scritte come prima; gruppi e ritaglio; guasto voluto")
    if "--camera" in sys.argv:
        print("Camera AutoCam (circa 6 minuti)");  test_camera()
    flush()
    print("\n" + timing_summary())
    ko = [n for n, ok in results if not ok]
    print(f"\n{len(results) - len(ko)}/{len(results)} test superati" + (f" — falliti: {ko}" if ko else ""))
    sys.exit(1 if ko else 0)
