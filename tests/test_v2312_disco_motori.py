# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — Calibrazione della camera: il disco di controllo fuori posto ha anche un'altra causa
(Jens, Ortur R2, 3-4/12/2026): da ferma, in attesa della foto, la scheda toglie corrente ai motori ($1) e cavi o tubo
dell'aria spostano la testa. Il messaggio lo dice solo quando $1 è stato letto ed è sotto 255, con il valore di
adesso per poterlo rimettere. (Il caso intero, con la macchina simulata che perde la posizione, è in
test_v2311_ortur_r2, verifica B4b.)
Uso: python tests/test_v2312_disco_motori.py
"""
import json
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(TMP, "prova.ini")
os.environ["FLC_LANG"] = "it"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


from freelasercut import camera as CAM  # noqa: E402


class Scheda:
    def __init__(self, letti):
        if letti is not None:
            self.board_settings = letti


for valore, atteso in (("25", "25"), ("0", "0"), ("254", "254"), ("25.000", "25"), (25, "25")):
    for chiave in (1, "1"):
        t = CAM.causa_motori(Scheda({chiave: valore, 130: "400"}))
        check(f"1 $1={valore!r} (chiave {chiave!r}): la frase c'è, con il valore di adesso e il rimando alla casella",
              "toglie corrente ai motori" in t and f"adesso {atteso})" in t and "console" not in t
              and "«Tieni alimentati i motori durante la calibrazione» spuntata." in t and t.startswith(" "), t)
for nome, letti in (("$1=255: i motori restano già alimentati", {1: "255"}), ("$1 non letto", {130: "400"}),
                    ("niente letto dalla scheda", {}), ("scheda senza impostazioni $", None),
                    ("valore illeggibile", {1: "abc"}), ("valore vuoto", {1: ""}), ("valore assente", {1: None}),
                    ("valore fuori scala", {1: "300"}), ("valore negativo", {1: "-1"})):
    check(f"2 {nome}: nessuna frase", CAM.causa_motori(Scheda(letti)) == "", CAM.causa_motori(Scheda(letti)))
check("2 controllore assente: nessuna frase, nessun errore", CAM.causa_motori(None) == "")
src = open(os.path.join(ROOT, "freelasercut", "camera.py"), encoding="utf-8").read()
check("3 la frase è attaccata ai due messaggi del disco di controllo (fermata e avviso)",
      src.count("+ causa_motori(self.ctl)") == 3  # 1.0: anche il finecorsa toccato per posizione persa and src.count("controlla le cinghie") == 1
      and src.count("le cinghie (soprattutto") == 1)
chiave = next(k for k in (json.load(open(os.path.join(ROOT, "freelasercut", "locale", "en.json"), encoding="utf-8")))
              if k.startswith("Altra causa possibile: da ferma")) if True else None
mancano = []
for lingua in ("en", "es", "fr", "pt", "de"):
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lingua + ".json"), encoding="utf-8"))
    t = cat.get(chiave, "")
    if not t or t == chiave or t.count("{0:g}") != 1 or "$1" not in t:
        mancano.append(lingua)
check("4 tradotta nelle cinque lingue, con i due segnaposto e i comandi intatti", not mancano, mancano)

# ------------------------------------------------------------ guasto messo apposta
vera = CAM.causa_motori
CAM.causa_motori = lambda ctl: vera(Scheda({1: "25"}))  # guasto: la frase esce sempre, anche con $1=255
t = CAM.causa_motori(Scheda({1: "255"}))
CAM.causa_motori = vera
check("X1 guasto «la frase esce anche con i motori già sempre alimentati»: 2 lo vede", t != "")

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
