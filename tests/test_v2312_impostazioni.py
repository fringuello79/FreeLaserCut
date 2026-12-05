# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — N3 del riesame della 0.23.11: impostazioni salvate rovinate che impedivano l'avvio per sempre.

Cinque impostazioni (`job_anchor`, `jog_feed`, `profile_path`, `recent`, `saved_positions`), se arrivavano con un tipo
sbagliato, facevano cadere la costruzione della finestra principale: errore e uscita, a ogni avvio.

A. Le letture con tipo e limiti (`freelasercut/impostazioni.py`): numeri, testi, elenchi, valori rovinati.
B. Le cinque impostazioni × valori rovinati: la finestra nasce e vale il predefinito.
C. I valori buoni valgono come prima.
D. Avvio di riserva: impostazioni messe da parte in un file (tutte, uguali), azzerate, finestra che nasce; se non
   nasce nemmeno così tornano com'erano; senza consenso non si tocca niente; copia non riuscita = niente azzerato.
E. A tappeto: ogni chiave letta dal programma, rovinata una alla volta, non impedisce più l'avvio (solo Classica).
X. Guasti messi apposta.
Uso: python tests/test_v2312_impostazioni.py [classica|banco]
"""
import json
import os
import re
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = TMP
INI = os.path.join(TMP, "prova.ini")
os.environ["FLC_SETTINGS_INI"] = INI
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


from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from freelasercut import impostazioni as imp  # noqa: E402
from freelasercut.profile import MachineProfile, config_dir  # noqa: E402
from freelasercut.settings_store import app_settings  # noqa: E402
from freelasercut.ui import main_window as mw  # noqa: E402

mw.apply_look(app)


class Finto:
    """Un archivio di impostazioni che risponde sempre con lo stesso valore."""

    def __init__(self, v):
        self.v = v

    def value(self, chiave, predefinito=None):
        return predefinito if self.v is KeyError else self.v


# ------------------------------------------------------------ A. letture con tipo e limiti
ROVINATI = ["abc", "", [1, 2], {"a": 1}, None, "nan", "inf", "1e999", True, b"x", 3.5]
check("A1 intero: valori rovinati -> il predefinito", all(imp.intero(Finto(v), "k", 7, 0, 8) == 7 for v in ROVINATI),
      [(v, imp.intero(Finto(v), "k", 7, 0, 8)) for v in ROVINATI if imp.intero(Finto(v), "k", 7, 0, 8) != 7])
check("A2 intero: valori buoni, anche scritti come testo", imp.intero(Finto("4"), "k", 0, 0, 8) == 4
      and imp.intero(Finto(4), "k", 0, 0, 8) == 4 and imp.intero(Finto("4.0"), "k", 0, 0, 8) == 4
      and imp.intero(Finto(KeyError), "k", 3, 0, 8) == 3)
check("A3 intero: fuori dai limiti -> il predefinito", imp.intero(Finto(9), "k", 0, 0, 8) == 0
      and imp.intero(Finto(-1), "k", 0, 0, 8) == 0 and imp.intero(Finto(10 ** 30), "k", 0, 0, 8) == 0)
rov_num = [v for v in ROVINATI if v != 3.5]
check("A4 numero: valori rovinati -> il predefinito",
      all(imp.numero(Finto(v), "k", 3000, 100, 36000) == 3000.0 for v in rov_num),
      [(v, imp.numero(Finto(v), "k", 3000, 100, 36000)) for v in rov_num])
check("A5 numero: buoni e limiti", imp.numero(Finto("1234.5"), "k", 3000, 100, 36000) == 1234.5
      and imp.numero(Finto(50), "k", 3000, 100, 36000) == 3000.0 and imp.numero(Finto(1e9), "k", 3000, 100, 36000) == 3000.0
      and isinstance(imp.numero(Finto(200), "k", 3000), float))
check("A6 testo: solo testi", imp.testo(Finto("C:/x.json"), "k") == "C:/x.json" and imp.testo(Finto([1, 2]), "k") == ""
      and imp.testo(Finto(5), "k", "d") == "d" and imp.testo(Finto(None), "k") == "")
check("A7 elenco di testi: un testo solo vale uno; il resto si scarta",
      imp.elenco_testi(Finto("a"), "k") == ["a"] and imp.elenco_testi(Finto(["a", 1, "", None, "b"]), "k") == ["a", "b"]
      and imp.elenco_testi(Finto(5), "k") == [] and imp.elenco_testi(Finto(None), "k") == []
      and imp.elenco_testi(Finto({}), "k") == [])
from freelasercut.ui.panels_machine import _posizione_buona  # noqa: E402

voci = json.dumps([{"name": "A", "x": 1, "y": 2}, {"name": 5, "x": "3", "y": 4.5}, {"x": 1}, "abc", None,
                   {"name": "N", "x": "nan", "y": 1}, {"name": "T", "x": True, "y": 1},
                   {"name": "Z", "x": 1, "y": 2, "z": 3}])
buone = imp.elenco_json(Finto(voci), "k", _posizione_buona)
check("A8 posizioni salvate: restano solo le voci con x e y numeri finiti; il nome mancante diventa «Posizione»",
      [(d["name"], d["x"], d["y"]) for d in buone] == [("A", 1.0, 2.0), ("Posizione", 3.0, 4.5), ("Z", 1.0, 2.0)]
      and buone[2].get("z") == 3, buone)
check("A9 posizioni salvate: testo non JSON, non un elenco, non un testo -> elenco vuoto",
      imp.elenco_json(Finto("{rotto"), "k", _posizione_buona) == [] and imp.elenco_json(Finto('{"a":1}'), "k", _posizione_buona) == []
      and imp.elenco_json(Finto([1, 2]), "k", _posizione_buona) == [] and imp.elenco_json(Finto(None), "k", _posizione_buona) == [])


# ------------------------------------------------------------ B/C. finestra principale
def pulisci():
    qs = app_settings()
    qs.clear()
    qs.sync()
    return qs


def finestra():
    w = mw.build_main_window()
    w.show()
    app.processEvents()
    return w


def chiudi(w):
    try:
        if w.ctl.connected:
            w.ctl.disconnect_port()
        w.hide()
        w.deleteLater()
        app.processEvents()
    except Exception:  # noqa: BLE001
        pass


def tutte_le_chiavi():
    chiavi = set()
    for base, _d, files in os.walk(os.path.join(ROOT, "freelasercut")):
        for f in files:
            if f.endswith(".py"):
                src = open(os.path.join(base, f), encoding="utf-8").read()
                chiavi |= set(re.findall(r"""\.value\(\s*["']([A-Za-z0-9_/\-\.]+)["']""", src))
    return sorted(chiavi)


def blocco(chiavi):
    """Per ogni chiave, un valore rovinato alla volta: costruisce la finestra. -> {chiave: [(guasto, errore)]}"""
    pulisci()
    vera = QSettings.value
    cur = {"k": None, "v": None}

    def value(self, key, *a, **kw):
        if key == cur["k"]:
            v = cur["v"]
            tipo = kw.get("type") or (a[1] if len(a) >= 2 else None)
            if tipo is not None:
                try:
                    return tipo(v)
                except Exception:  # noqa: BLE001 — come Qt: tipo chiesto e valore non convertibile = valore vuoto
                    return tipo()
            return v
        return vera(self, key, *a, **kw)

    QSettings.value = value
    blocchi = {}
    for guasto in ("abc", [1, 2]):
        for k in chiavi:
            cur.update(k=k, v=guasto)
            try:
                chiudi(finestra())
            except Exception as ex:  # noqa: BLE001
                blocchi.setdefault(k, []).append((repr(guasto), type(ex).__name__ + ": " + str(ex)[:50]))
    cur.update(k=None)
    QSettings.value = vera
    return blocchi


_parte = [a for a in sys.argv if a.startswith("--blocco=")]
if _parte:  # una fetta del controllo a tappeto, in un processo a parte (le finestre costruite in fila rallentano)
    a, b = (int(x) for x in _parte[0].split("=")[1].split(":"))
    print("BLOCCHI " + json.dumps(blocco(tutte_le_chiavi()[a:b])), flush=True)
    os._exit(0)


CINQUE = {"job_anchor": ["abc", [1, 2], "99", "-3", "nan", ""],
          "jog_feed": ["abc", [1, 2], "nan", "1e999", "-5", ""],
          "profile_path": [[1, 2], 5, ["a", "b"]],
          "recent": [[1, 2], 5, "abc", [None, 3.5]],
          "saved_positions": [[1, 2], "abc", "{rotto", '[{"x": "boh"}]', '{"a": 1}', 5]}
for chiave, valori in CINQUE.items():
    cadute = []
    for v in valori:
        qs = pulisci()
        qs.setValue(chiave, v)
        qs.sync()
        try:
            w = finestra()
        except Exception as ex:  # noqa: BLE001
            cadute.append((v, type(ex).__name__, str(ex)[:60]))
            continue
        if chiave == "job_anchor" and w.laser.anchor.value != 0:
            cadute.append((v, "valore", w.laser.anchor.value))
        if chiave == "jog_feed" and abs(w.move.feed.value() - 3000) > 1e-6:
            cadute.append((v, "valore", w.move.feed.value()))
        if chiave == "saved_positions" and w.move.saved.count() != 0:
            cadute.append((v, "valore", w.move.saved.count()))
        if chiave == "recent" and len(w.m_recent.actions()) != 0:
            cadute.append((v, "valore", len(w.m_recent.actions())))
        chiudi(w)
    check(f"B «{chiave}» rovinata ({len(valori)} modi): la finestra nasce e vale il predefinito", not cadute, cadute)

qs = pulisci()
f1, f2 = os.path.join(TMP, "uno.flcut"), os.path.join(TMP, "due.flcut")
for f in (f1, f2):
    open(f, "w").close()
pr = MachineProfile()
pr.name = "Profilo di prova N3"
pr.bed_x = 123.0
pp = os.path.join(TMP, "profilo_n3.json")
with open(pp, "w", encoding="utf-8") as fh:
    json.dump(pr.file_dict(), fh)
qs.setValue("job_anchor", 4)
qs.setValue("jog_feed", 1234)
qs.setValue("recent", [f1, f2])
qs.setValue("profile_path", pp)
qs.setValue("saved_positions", json.dumps([{"name": "Angolo", "x": 10.0, "y": 20.0}, {"name": "Centro", "x": 200, "y": 150}]))
qs.sync()
w = finestra()
check("C1 valori buoni: aggancio 4, velocità 1234, due file recenti, due posizioni, profilo scelto",
      w.laser.anchor.value == 4 and abs(w.move.feed.value() - 1234) < 1e-6 and len(w.m_recent.actions()) == 2
      and w.move.saved.count() == 2 and abs(w.profile.bed_x - 123.0) < 1e-6,
      (w.laser.anchor.value, w.move.feed.value(), len(w.m_recent.actions()), w.move.saved.count(), w.profile.bed_x))
w._add_recent(os.path.join(TMP, "tre.flcut"))
check("C2 un file aperto va in cima ai recenti come prima", app_settings().value("recent")[0].endswith("tre.flcut")
      and len(app_settings().value("recent")) == 3)
chiudi(w)
qs = pulisci()
qs.setValue("recent", f1)  # Qt salva un elenco di un solo testo come testo
qs.sync()
w = finestra()
check("C3 un solo file recente salvato come testo: resta un file recente", len(w.m_recent.actions()) == 1)
chiudi(w)

# ------------------------------------------------------------ D. avvio di riserva
qs = pulisci()
qs.setValue("job_anchor", 4)
qs.setValue("lang", "it")
qs.setValue("gruppo/chiave", "valore")
qs.setValue("elenco", ["a", "b"])
qs.sync()
prima = {k: qs.value(k) for k in qs.allKeys()}
cart = os.path.join(TMP, "da_parte")
dest = imp.metti_da_parte(qs, cart)
copia = QSettings(dest, QSettings.IniFormat)
check("D1 messe da parte: file nella cartella, tutte le chiavi con gli stessi valori, impostazioni azzerate",
      os.path.dirname(dest) == cart and os.path.basename(dest).startswith("impostazioni-messe-da-parte-")
      and {k: (str(v) if isinstance(v, int) else v) for k, v in ((k, copia.value(k)) for k in copia.allKeys())}
      == {k: (str(v) if isinstance(v, int) else v) for k, v in prima.items()}
      and app_settings().allKeys() == [], ({k: copia.value(k) for k in copia.allKeys()}, prima))
n = imp.rimetti(app_settings(), dest)
dopo = {k: app_settings().value(k) for k in app_settings().allKeys()}
check("D2 rimesse: tornano tutte", n == len(prima) and set(dopo) == set(prima)
      and dopo["elenco"] == ["a", "b"] and str(dopo["job_anchor"]) == "4", dopo)

qs = pulisci()
qs.setValue("job_anchor", 4)
qs.sync()
bloccata = os.path.join(TMP, "file_non_cartella")
open(bloccata, "w").close()
try:
    imp.metti_da_parte(app_settings(), os.path.join(bloccata, "sotto"))
    alzata = False
except OSError:
    alzata = True
check("D3 copia non riuscita: errore e niente azzerato", alzata and str(app_settings().value("job_anchor")) == "4")


def exc_finto():
    try:
        raise ValueError("finta caduta della finestra")
    except ValueError:
        return sys.exc_info()


qs = pulisci()
qs.setValue("job_anchor", 4)
qs.setValue("flc_prova", "resta")
qs.sync()
try:
    raise ValueError("x")
except ValueError:
    w = mw.avvio_di_riserva(sys.exc_info(), chiedi=lambda: False)
check("D4 senza consenso: nessuna finestra e impostazioni intatte", w is None
      and app_settings().value("flc_prova") == "resta")
try:
    raise ValueError("x")
except ValueError:
    w = mw.avvio_di_riserva(sys.exc_info())
check("D5 senza finestre di dialogo (prove, avvii automatici): nessuna domanda, come prima", w is None
      and app_settings().value("flc_prova") == "resta")
try:
    raise ValueError("x")
except ValueError:
    w = mw.avvio_di_riserva(sys.exc_info(), chiedi=lambda: True)
messi = [f for f in os.listdir(config_dir()) if f.startswith("impostazioni-messe-da-parte-")]
check("D6 con il consenso: la finestra nasce con le impostazioni predefinite e le vecchie sono in un file",
      w is not None and app_settings().value("flc_prova") is None and len(messi) == 1
      and QSettings(os.path.join(config_dir(), messi[0]), QSettings.IniFormat).value("flc_prova") == "resta",
      (w, messi))
check("D7 la barra di stato dice dove sono finite", w is not None and messi and messi[0] in w.statusBar().currentMessage(),
      w.statusBar().currentMessage() if w is not None else "")
check("D8 le preferenze del vecchio nome non vengono ripescate", str(app_settings().value("_migrato_da_freeburn")) == "1")
if w is not None:
    chiudi(w)

qs = pulisci()
qs.setValue("flc_prova", "resta")
qs.sync()


def rotta():
    raise RuntimeError("la finestra non nasce comunque")


try:
    raise ValueError("x")
except ValueError:
    w = mw.avvio_di_riserva(sys.exc_info(), chiedi=lambda: True, factory=rotta)
check("D9 la finestra non nasce nemmeno così: nessuna finestra e le impostazioni tornano com'erano",
      w is None and app_settings().value("flc_prova") == "resta")

# ------------------------------------------------------------ E. a tappeto: ogni chiave, rovinata una alla volta
if UI == "classica":
    import subprocess
    from concurrent.futures import ThreadPoolExecutor

    chiavi = tutte_le_chiavi()
    FETTA = 14

    def fetta(a):
        env = dict(os.environ, FLC_SETTINGS_INI=os.path.join(tempfile.mkdtemp(), "fetta.ini"))
        r = subprocess.run([sys.executable, os.path.abspath(__file__), f"--blocco={a}:{a + FETTA}"], env=env,
                           capture_output=True, text=True, timeout=900)
        riga = [x for x in r.stdout.splitlines() if x.startswith("BLOCCHI ")]
        return json.loads(riga[-1][8:]) if riga else {"(fetta %d non finita)" % a: [(r.returncode, r.stderr[-200:])]}

    blocchi = {}
    with ThreadPoolExecutor(2) as ex:
        for d in ex.map(fetta, range(0, len(chiavi), FETTA)):
            blocchi.update(d)
    check(f"E1 a tappeto: {len(chiavi)} chiavi × 2 guasti, nessuna impedisce l'avvio", len(chiavi) > 80 and not blocchi,
          blocchi)
    print(f"      chiavi provate: {len(chiavi)}", flush=True)

# ------------------------------------------------------------ X. guasti messi apposta
vero_int = imp.intero
imp.intero = lambda qs, k, d, *a: int(qs.value(k, d))
qs = pulisci()
qs.setValue("job_anchor", "abc")
qs.sync()
try:
    w = finestra()
    chiudi(w)
    caduta = False
except Exception:  # noqa: BLE001
    caduta = True
imp.intero = vero_int
check("X1 guasto «lettura senza controllo» (com'era): con job_anchor rovinata la finestra non nasce (B lo vede)", caduta)
vero_json = imp.elenco_json
imp.elenco_json = lambda qs, k, valida: json.loads(qs.value(k, "[]"))
qs = pulisci()
qs.setValue("saved_positions", '[{"x": "boh"}]')
qs.sync()
try:
    w = finestra()
    chiudi(w)
    caduta = False
except Exception:  # noqa: BLE001
    caduta = True
imp.elenco_json = vero_json
check("X2 guasto «posizioni non controllate»: la finestra non nasce (B lo vede)", caduta)
vera_mdp = imp.metti_da_parte
imp.metti_da_parte = lambda qs, cartella, quando=None: (qs.clear(), qs.sync(), os.path.join(cartella, "niente.ini"))[2]
qs = pulisci()
qs.setValue("flc_prova", "resta")
qs.sync()
try:
    raise ValueError("x")
except ValueError:
    w = mw.avvio_di_riserva(sys.exc_info(), chiedi=lambda: True, factory=rotta)
imp.metti_da_parte = vera_mdp
check("X3 guasto «azzera senza copiare»: le impostazioni vanno perse (D9 lo vede)",
      app_settings().value("flc_prova") is None)

pulisci()
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
