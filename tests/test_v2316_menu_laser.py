# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.16 (Ale): il menu Laser in gruppi con sottomenu. Da 31 righe a 18: in vista i comandi di ogni lavoro, nello
stesso ordine; Materiali, Livelli, Sicurezza, Telecamere, «Ore, costi e manutenzione» e «Configurazione della
macchina» diventano sottomenu. Nessun comando cambia nome, scorciatoia o funzione.

M1 struttura letta dal programma vero: ordine, sottomenu, nessuna azione persa o doppia
M2 scorciatoie: ogni azione dei sottomenu è agganciata alla finestra (funziona a menu chiuso); Ctrl+M apre la libreria
M3 ricerca dei comandi e Lucio: ogni voce si trova, con il percorso nuovo
M4 ogni percorso «Laser → …» scritto nel programma, nelle traduzioni, in Lucio, nel README e nel sito esiste davvero
X  guasti voluti
Uso: python tests/test_v2316_menu_laser.py [classica|banco]
"""
import glob
import json
import os
import re
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Discard))
from freelasercut.ui.main_window import MainWindow  # noqa: E402

UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


w = MainWindow()
app.processEvents()
rev = {v: k for k, v in w.acts.items()}
OLD = ["connect", "home", "unlock_m", "frame", "verify", "preview", "start", "pause", "stop", "materials", "taratura",
       "material_test", "learned", "layers_as_default", "layers_factory", "fire_guard", "head_cam", "camera_calib",
       "zones", "phone", "rotary", "hours", "cool", "costs", "identify", "serial_speed", "k40_connect", "scan_offset", "autofocus",
       "board_backup", "profile_export", "profile_import",
       "materials_export", "materials_import",  # 0.23.18: esporta e importa la libreria dei materiali
       "autocal", "calibra_piano",  # 0.23.19: Autocalibrazione, Calibra la telecamera del piano
       "axis_calib",  # 0.23.19: Calibra gli assi (in prova)
       "kerf_test",  # 0.25.0: Test del kerf (in prova)
       "pointer", "laser_on_cross"]  # 0.25.1: puntatore rosso (in prova)
GROUPS = {"Materiali": ["materials", "taratura", "material_test", "kerf_test", "learned", "materials_export",
                        "materials_import"],
          "Livelli": ["layers_as_default", "layers_factory"], "Sicurezza": ["fire_guard", "zones", "cool"],
          "Telecamere": ["calibra_piano", "autocal", "head_cam", "camera_calib"], "Ore, costi e manutenzione": ["costs", "hours"],
          "Configurazione della macchina": ["identify", "serial_speed", "k40_connect", "scan_offset", "axis_calib", "pointer",
                                            "autofocus", "board_backup", "profile_export", "profile_import"]}


def tree(menu):
    out = []
    for a in menu.actions():
        if a.isSeparator():
            out.append("-")
        elif a.menu() is not None:
            out.append((a.text().replace("&", ""), tree(a.menu())))
        else:
            out.append(rev.get(a, a.text()))
    return out


t = tree(w.m_laser)
top = [x if isinstance(x, str) else x[0] for x in t]
check("M1 in vista i comandi di ogni lavoro, nello stesso ordine di prima",
      top[:13] == ["connect", "-", "home", "unlock_m", "-", "Muovi la testa con la tastiera", "frame", "verify",
                   "preview", "-", "start", "pause", "stop"], top[:13])
groups = {x[0]: [k for k in x[1] if k != "-"] for x in t if not isinstance(x, str) and x[0] in GROUPS}
check("M2 sei sottomenu per argomento, con le voci giuste nell'ordine di prima", groups == GROUPS, groups)
flat = [k for k in w.laser_menu_actions() if not k.isSeparator() and k.menu() is None]
keys = [rev.get(a) for a in flat if rev.get(a) and not rev.get(a, "").startswith("kb_")]
check("M3 nessuna azione persa o doppia: le 30 di prima più «Pause di raffreddamento…», «Costi e preventivo del lavoro…» ed esporta/importa dei materiali (0.23.18), «Calibrazione dai lavori…» (0.23.19), una volta sola", sorted(keys) == sorted(OLD) and
      len(keys) == len(set(keys)), sorted(set(OLD) ^ set(keys)))
vis = sum(1 for a in w.m_laser.actions() if not a.isSeparator() and a.isVisible())
check("M4 righe visibili nel menu: 18 (erano 31)", vis == 18, vis)
in_win = [k for g in GROUPS.values() for k in g if w.acts[k] not in w.actions()]
check("M5 scorciatoie: ogni azione dei sottomenu è agganciata alla finestra (vale a menu chiuso)", not in_win, in_win)
check("M6 Ctrl+M resta la scorciatoia della Libreria materiali", w.acts["materials"].shortcut().toString() == "Ctrl+M")

# ---- ricerca dei comandi: legge i menu come prima, con il percorso
from freelasercut.ui.banco import _clean  # noqa: E402

paths = {}


def walk(menu, path):
    for a in menu.actions():
        if a.isSeparator():
            continue
        if a.menu() is not None:
            walk(a.menu(), path + [_clean(a.text())])
        else:
            paths.setdefault(rev.get(a), " › ".join(path))  # come la ricerca: vale il primo menu (Laser viene prima)


for a in w.menuBar().actions():
    if a.menu() is not None:
        walk(a.menu(), [_clean(a.text())])
miss = [(k, paths.get(k)) for g, ks in GROUPS.items() for k in ks if paths.get(k) != "Laser › " + g]
check("M7 ricerca dei comandi: ogni voce spostata si trova, con il percorso «Laser › gruppo»", not miss, miss)

# ---- percorsi scritti nei testi
LANG_FILES = {"en": json.load(open(os.path.join(ROOT, "freelasercut/locale/en.json"), encoding="utf-8")),
              "de": json.load(open(os.path.join(ROOT, "freelasercut/locale/de.json"), encoding="utf-8"))}


def menu_paths(lang):
    """Tutti i percorsi del menu Laser nella lingua: ["Laser → Gruppo → Voce", …] (senza «…»)."""
    def tr_(s):
        s = s.replace("&", "")
        return s if lang == "it" else LANG_FILES[lang].get(s, LANG_FILES[lang].get(s + "…", s)).rstrip("…") \
            if False else (s if lang == "it" else (LANG_FILES[lang].get(s) or s))
    out = set()
    for a in w.m_laser.actions():
        if a.isSeparator():
            continue
        if a.menu() is not None:
            g = tr_(w_src.get(a.text(), a.text()))
            for b in a.menu().actions():
                if not b.isSeparator():
                    out.add(("Laser", g, tr_(w_src.get(b.text(), b.text())).rstrip("…")))
        else:
            out.add(("Laser", tr_(w_src.get(a.text(), a.text())).rstrip("…")))
    return out


w_src = {}  # testo mostrato -> frase italiana (qui il programma è in italiano: uguali)
ARROW = re.compile(r"Laser (?:→|&rarr;) ([^\n]{0,140})")
STOP = re.compile(r"[»*\"“”<(:;.,…]|\s—|\\n|'\)")


# 0.23.18 (avanzo della 0.23.16): le frasi lunghe nei sorgenti sono spezzate in più stringhe su più righe
# («… Laser → Sicurezza → "\n "Zone vietate…»): prima di cercare i percorsi le stringhe vicine si uniscono, e nei testi
# (README, guida) le righe a capo dentro un paragrafo diventano spazi.
GIUNTA_PY = re.compile(r'(["\'])[ \t]*\n[ \t]*(?:[rRfFbBuU]{1,2})?(["\'])')
GIUNTA_TESTO = re.compile(r"(?<=\S)[ \t]*\n[ \t]*(?![-*#>|\d\n<])")


def unisci(text, kind="py"):
    if kind == "py":
        return GIUNTA_PY.sub(lambda m: "" if m.group(1) == m.group(2) else m.group(0), text)
    return GIUNTA_TESTO.sub(" ", text)


def leggi(path):
    text = open(path, encoding="utf-8").read()
    return unisci(text, "py" if path.endswith(".py") else "testo")


def written(text):
    for m in ARROW.finditer(text):
        rest = m.group(1).lstrip("«*\"„“ ")
        parts = [p.strip() for p in rest.split(" → ")]
        out = []
        for p in parts:
            cut = STOP.search(p)
            seg = (p[:cut.start()] if cut else p).strip().strip("«»*\"„“")
            out.append(seg)
            if cut and cut.start() < len(p):
                break
        yield tuple(["Laser"] + [x for x in out if x])


def bad_paths(text, lang):
    known = menu_paths(lang)
    groups = {p[1] for p in known if len(p) == 3}
    items = {p[-1] for p in known}
    bad = []
    for p in written(text):
        if len(p) < 2:
            continue
        head = p[1]
        if len(p) >= 3 and head in groups:
            # «Laser → Gruppo → Voce»: la voce deve stare in quel gruppo (si accetta l'inizio, il testo può continuare)
            if not any(k[1] == head and (p[2].startswith(k[2]) or k[2].startswith(p[2])) for k in known if len(k) == 3):
                bad.append(" → ".join(p))
        elif any(len(k) == 3 and (head.startswith(k[2]) and k[2]) for k in known):
            bad.append(" → ".join(p))  # voce di un sottomenu scritta senza il gruppo
    return bad


bad = []
sources = [f for f in glob.glob(os.path.join(ROOT, "freelasercut/**/*.py"), recursive=True)
           if not f.endswith(("schede_en.py", "schede_de.py"))]
for f in sources + [os.path.join(ROOT, "README.md"), os.path.join(ROOT, "docs/costrutto.html")]:
    for b in bad_paths(leggi(f), "it"):
        bad.append((os.path.relpath(f, ROOT), b))
for f, lang in (("freelasercut/lucio/schede_en.py", "en"), ("freelasercut/lucio/schede_de.py", "de")):
    for b in bad_paths(leggi(os.path.join(ROOT, f)), lang):
        bad.append((f, b))
for lang in ("en", "de"):
    for v in LANG_FILES[lang].values():
        for b in bad_paths(v, lang):
            bad.append((lang + ".json", b))
n_paths = sum(len(list(written(leggi(f)))) for f in sources)
spezzati = [f for f in sources if any(len(" ".join(x)) > len(" ".join(y)) for x, y in
                                      zip(written(leggi(f)), written(open(f, encoding="utf-8").read())))]
check("M8a la prova legge davvero i percorsi scritti nel programma (almeno 50)", n_paths >= 50, n_paths)
check("M8 ogni percorso «Laser → …» scritto (programma, Lucio it/en/de, traduzioni en/de, README, guida) esiste nel "
      "menu vero", not bad, bad[:8])

# ---- guasti voluti
check("M8b le frasi spezzate su più righe si leggono intere (oggi 5 file del programma con percorsi spezzati)",
      len(spezzati) >= 5, len(spezzati))
fake = "Laser → Riconosci la macchina… e poi"
check("X1 guasto voluto: un percorso senza il gruppo nuovo viene visto da M8", bool(bad_paths(fake, "it")))
fake2 = "Laser → Sicurezza → Libreria materiali…"
check("X2 guasto voluto: una voce nel gruppo sbagliato viene vista da M8", bool(bad_paths(fake2, "it")))
fake3 = 'x = tr("Apri Laser → Configurazione della macchina → "\n          "Libreria materiali… per scegliere")\n'
check("X4 guasto voluto: un percorso sbagliato spezzato su due righe viene visto da M8",
      bool(bad_paths(unisci(fake3), "it")) and not bad_paths(fake3, "it"), bad_paths(unisci(fake3), "it"))
fake4 = "Apri Laser → Configurazione della\nmacchina → Libreria materiali… per scegliere.\n"
check("X5 guasto voluto: un percorso sbagliato a capo nel README viene visto da M8",
      bool(bad_paths(unisci(fake4, "testo"), "it")), bad_paths(unisci(fake4, "testo"), "it"))
sub = w.m_laser_groups[[k for k in w.m_laser_groups if k.replace("&", "") == "Sicurezza"][0]]
sub.removeAction(w.acts["zones"])
lost = sorted(set(OLD) - {rev.get(a) for a in w.laser_menu_actions()})
sub.addAction(w.acts["zones"])
check("X3 guasto voluto: un'azione tolta da un sottomenu viene vista da M3", lost == ["zones"], lost)

w.editor.dirty = False
print(f"\n{sum(results)}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if all(results) else 1)
