# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — Compensato di betulla nella libreria dei materiali (Ale, 3/12/2026): solo i tagli.

Dati: tabella ufficiale AlgoLaser «Check Material Settings By Machine», «Birch Plywood», potenza 100 %:
  22 W (Alpha 22W = Delta 22W):  4 mm 400 mm/min ×1 · 6 mm 300 ×1 · 9 mm 100 ×1 · 12 mm 100 ×3
  40 W (Delta 40W = Alpha MK2 40W): 15 mm 200 ×1 · 20 mm 200 ×4
Ogni riga si adatta dai SUOI watt (22 o 40), non dai 48 W del B1 della tabella di base. Niente incisione della
betulla (righe del produttore non coerenti fra loro) e niente ulivo (nessun produttore pubblica valori).

A. le righe sono quelle della tabella      B. adattamento alla potenza dell'utente
C. tutte le altre voci identiche a prima (impronte prese dalla 0.23.11)
D. voce dell'utente con lo stesso nome; fonte mostrata; traduzioni      X. guasti messi apposta
Uso: python tests/test_v2312_betulla.py
"""
import hashlib
import json
import os
import sys
import tempfile
from dataclasses import asdict

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(TMP, "prova.ini")
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


from freelasercut.core import materials as M  # noqa: E402
from freelasercut.grbl import optical_watts  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402

B = "Compensato di betulla"
# spessore: (velocità, passate, watt della tabella) — copiati dalla pagina del produttore, non dal programma
TABELLA = {4: (400, 1, 22), 6: (300, 1, 22), 9: (100, 1, 22), 12: (100, 3, 22), 15: (200, 1, 40), 20: (200, 4, 40)}


def betulla(ratio=None, model=None, reference=False):
    return {m.thickness: m for m in M.library(ratio, model, reference) if m.name == B}


# ------------------------------------------------------------ A. le righe
grezze = betulla()
check("A1 sei tagli, agli spessori della tabella", sorted(grezze) == sorted(float(k) for k in TABELLA), sorted(grezze))
check("A2 potenza non nota: valori della tabella così come sono (100 %, velocità e passate)",
      all((grezze[t].power, grezze[t].speed, grezze[t].passes) == (100.0, float(v), p) for t, (v, p, _w) in
          TABELLA.items()), {t: (m.power, m.speed, m.passes) for t, m in grezze.items()})
check("A3 sono tagli in linea, senza sfocatura, con la fonte scritta in ogni riga",
      all(m.operation == "taglio" and m.mode == "line" and m.defocus == 0 and m.source == "AlgoLaser"
          and m.machine == f"AlgoLaser {TABELLA[int(t)][2]} W" for t, m in grezze.items()),
      [(m.source, m.machine) for m in grezze.values()])
tutte = M.library() + M.library(0.5) + M.library(None, None, True)
check("A4 niente incisione della betulla e niente ulivo", not any(m.name == B and m.operation != "taglio" for m in tutte)
      and not any("uliv" in m.name.lower() or "olive" in m.name.lower() for m in tutte))
check("A5 la potenza di riferimento scritta nella libreria è quella del profilo del B1",
      M.REFERENCE_WATTS == optical_watts(MachineProfile().optical_power) == 48.0)

# ------------------------------------------------------------ B. adattamento
v22 = betulla(22 / 48)
check("B1 laser da 22 W: i quattro spessori della tabella a 22 W identici alla tabella",
      all((v22[t].power, v22[t].speed, v22[t].passes) == (100.0, float(TABELLA[t][0]), TABELLA[t][1]) for t in
          (4, 6, 9, 12)), {t: (m.power, m.speed, m.passes) for t, m in v22.items()})
v40 = betulla(40 / 48)
check("B2 laser da 40 W: 15 e 20 mm identici alla tabella a 40 W; 4 mm con meno potenza (22/40 = 55 %)",
      all((v40[t].power, v40[t].speed, v40[t].passes) == (100.0, float(TABELLA[t][0]), TABELLA[t][1]) for t in (15, 20))
      and (v40[4].power, v40[4].speed, v40[4].passes) == (55.0, 400.0, 1), (v40[4].power, v40[4].speed))
b1 = betulla(None, None, True)
check("B3 sul B1 (48 W): stessa energia per millimetro della tabella, non i valori a 22 W spacciati per 48",
      (b1[4].power, b1[4].speed, b1[4].passes) == (46.0, 400.0, 1) and (b1[15].power, b1[15].speed) == (83.0, 200.0)
      and (b1[12].power, b1[12].speed, b1[12].passes) == (46.0, 100.0, 3),
      {t: (m.power, m.speed, m.passes) for t, m in b1.items()})
for t, m in b1.items():
    v, p, w = TABELLA[int(t)]
    e_tab = w * 1.0 * p / v
    e_b1 = 48.0 * m.power / 100.0 * m.passes / m.speed
    if abs(e_b1 / e_tab - 1) > 0.02:
        check(f"B4 energia per millimetro a {t:g} mm", False, (e_tab, e_b1))
        break
else:
    check("B4 sul B1 l'energia per millimetro di ogni riga è quella della tabella (entro l'arrotondamento, 2 %)", True)
v10 = betulla(10 / 48)
check("B5 laser da 10 W: più lento e, sotto la velocità minima, più passate (mai sotto 100 mm/min)",
      (v10[4].power, v10[4].speed, v10[4].passes) == (100.0, 180.0, 1) and v10[9].speed == M.MIN_SPEED
      and v10[9].passes == 3 and all(m.speed >= M.MIN_SPEED and m.power == 100.0 for m in v10.values()),
      {t: (m.power, m.speed, m.passes) for t, m in v10.items()})
check("B6 il B1 con la potenza scritta dall'utente (48 W) dà gli stessi valori del B1 riconosciuto",
      {t: (m.power, m.speed, m.passes) for t, m in betulla(1.0).items()}
      == {t: (m.power, m.speed, m.passes) for t, m in b1.items()})
check("B7 le macchine con la tabella ufficiale loro (Sculpfun E1, iCube) restano con la loro: niente betulla lì",
      not betulla(None, "Sculpfun E1 12W") and not betulla(0.25, "Sculpfun iCube Ultra 12W"))

# ------------------------------------------------------------ C. le altre voci identiche a prima
PRIMA = {"tabella": [51, "6f9a857d36bed350"], "10W": [51, "58b9cf63dfa643e5"], "20W": [51, "5b32cb19f261dddb"],
         "22W": [51, "46b5279e73083400"], "60W": [51, "09e88cac7d45b4eb"], "E1 12W": [16, "7beaa0d8a8f97857"],
         "E1 12W r": [16, "7beaa0d8a8f97857"], "iCube": [14, "a3c7cb6bf59c7c54"], "iCube IR": [7, "9b306029a4909581"]}
CASI = (("tabella", None, None), ("10W", 10 / 48, None), ("20W", 20 / 48, None), ("22W", 22 / 48, None),
        ("60W", 60 / 48, None), ("E1 12W", None, "Sculpfun E1 12W"), ("E1 12W r", 0.25, "Sculpfun E1 12W"),
        ("iCube", None, "Sculpfun iCube Ultra 12W"), ("iCube IR", None, "Sculpfun iCube Ultra Dual 1.2W IR"))


def impronte(reference=False):
    out = {}
    for nome, ratio, model in CASI:
        voci = [asdict(m) for m in M.library(ratio, model, reference) if m.name != B]
        out[nome] = [len(voci), hashlib.sha256(json.dumps(voci, sort_keys=True,
                                                          ensure_ascii=False).encode()).hexdigest()[:16]]
    return out


ora = impronte()
check("C1 tutte le altre voci (tabella di base a 5 potenze, Sculpfun E1, iCube) identiche alla 0.23.11",
      ora == PRIMA, {k: v for k, v in ora.items() if PRIMA[k] != v})
check("C2 …anche quando la macchina è il B1", impronte(True) == PRIMA)
check("C3 la tabella di base «builtin()» non è cambiata: la betulla sta a parte", not any(m.name == B for m in M.builtin())
      and len(M.builtin()) == 51)

# ------------------------------------------------------------ D. voce dell'utente, fonte, traduzioni
mia = M.Material(B, "taglio", 4.0, 77.0, 555.0, 2, 0.0, "line", 0.1, "la mia", "Personale", "mia")
M.save_user([mia])
lib = [m for m in M.library(None, None, True) if m.name == B]
check("D1 voce dell'utente «Compensato di betulla» 4 mm: vince la sua, le altre cinque restano",
      len(lib) == 6 and [m for m in lib if m.thickness == 4.0][0].speed == 555.0
      and lib[0].source == "Personale", [(m.thickness, m.speed, m.source) for m in lib])
M.save_user([])
check("D2 i testi della betulla sono fra quelli da tradurre", B in M.table_texts())
mancano = []
for lingua, atteso in (("en", "Birch plywood"), ("es", "Contrachapado de abedul"), ("fr", "Contreplaqué de bouleau"),
                       ("pt", "Compensado de bétula"), ("de", "Birkensperrholz")):
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lingua + ".json"), encoding="utf-8"))
    if cat.get(B) != atteso:
        mancano.append((lingua, cat.get(B)))
check("D3 nome tradotto nelle cinque lingue", not mancano, mancano)

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from freelasercut.ui import main_window as mw  # noqa: E402
from freelasercut.ui.dialogs_materials import MaterialLibraryDialog  # noqa: E402

mw.apply_look(app)
w = mw.build_main_window()


def nella_finestra():
    d = MaterialLibraryDialog(None, w)
    out = {}
    for i in range(d.tree.topLevelItemCount()):
        top = d.tree.topLevelItem(i)
        for it in [top] + [top.child(j) for j in range(top.childCount())]:
            m = it.data(0, 0x0100)  # Qt.UserRole
            if m is not None and getattr(m, "name", "") == B:
                d.tree.setCurrentItem(it)
                app.processEvents()
                out[m.thickness] = (m.power, m.speed, m.passes, d.src.text())
    d.deleteLater()
    return out


check("D4 la macchina di partenza è il B1 della tabella", w.material_reference() and w.material_ratio() is None)
f = nella_finestra()
check("D5 finestra dei materiali sul B1: betulla 4 mm al 46 % e detto che è una stima per 48 W dalla tabella AlgoLaser",
      len(f) == 6 and f[4.0][:3] == (46.0, 400.0, 1) and "48" in f[4.0][3] and "AlgoLaser" in f[4.0][3]
      and "Stima" in f[4.0][3], f.get(4.0))
da_claude = [x for x in w.remote.c_list_materials("betulla")] if hasattr(w, "remote") else None
if da_claude is not None:
    check("D6 anche l'elenco dei materiali chiesto da fuori dà la betulla adattata al B1",
          len(da_claude) == 6 and {x["thickness_mm"]: x["power_pct"] for x in da_claude}[4.0] == 46.0, da_claude[:2])

# ------------------------------------------------------------ X. guasti messi apposta
vera = M.other_tables
M.other_tables = lambda ratio=None, reference=False: [M.scaled(m, ratio) if ratio else m for m in vera()]
g = betulla(None, None, True)
g22 = betulla(22 / 48)
M.other_tables = vera
check("X1 guasto «watt della riga ignorati» (valori a 22 W mostrati come a 48 W): B1 e B3 lo vedono",
      (g[4].power, g[4].speed) == (100.0, 400.0) and g22[4].speed != 400.0, (g[4].power, g[4].speed, g22[4].speed))
vera_t = list(M._BIRCH_CUT)
M._BIRCH_CUT[0] = (B, 4, 100, 4000, 1, 22)
g = betulla()
M._BIRCH_CUT[:] = vera_t
check("X2 guasto «uno zero in più nella velocità»: A2 lo vede", g[4].speed != TABELLA[4][0])
vera_l = M.library
M.library = lambda ratio=None, model=None, reference=False: vera_l(ratio, model, reference) + [
    M.Material(B, "incisione", 0, 100, 10000)]
c = M.library()
M.library = vera_l
check("X3 guasto «incisione della betulla presente»: A4 lo vede", any(m.name == B and m.operation != "taglio" for m in c))

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
