# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.18: polacco (traduzione di pawliklk-cmyk, PR #43; integrata il 16/12/2026).

Oltre al catalogo (controllato da test_v06 come le altre lingue) qui si controlla quello che una lingua nuova tocca
fuori dal catalogo: segnaposto e tag HTML uguali all'originale in ogni voce, nomi corti sotto le icone, data in
lettere, virgola decimale, e che due comandi diversi non abbiano lo stesso nome nel menu dei nodi.
P. Catalogo.   N. Nomi corti.   D. Data e numeri.   F. Guasto messo apposta.
Uso: python tests/test_v2318_polacco.py
"""
import datetime
import json
import os
import re
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
_T = tempfile.mkdtemp()
os.environ["APPDATA"] = _T
os.environ["XDG_CONFIG_HOME"] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import i18n  # noqa: E402
from freelasercut.ui import cmd_labels, dialogs_novita  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


def cat(lang):
    return json.load(open(os.path.join(ROOT, "freelasercut", "locale", lang + ".json"), encoding="utf-8"))


SEGN = re.compile(r"\{[^{}]*\}")
TAG = re.compile(r"</?[a-zA-Z][^<>]*>")


def difetti(pl):
    """Voci del catalogo con segnaposto o tag HTML diversi dall'originale, o vuote."""
    out = []
    for k, v in pl.items():
        if not isinstance(v, str) or not v.strip():
            out.append(("vuota", k))
        elif sorted(SEGN.findall(k)) != sorted(SEGN.findall(v)):
            out.append(("segnaposto", k))
        elif sorted(t.lower() for t in TAG.findall(k)) != sorted(t.lower() for t in TAG.findall(v)):
            out.append(("tag", k))
    return out


print("P. Catalogo")
pl, en = cat("pl"), cat("en")
check("P1 il polacco è fra le lingue, con il suo nome", i18n.LANGUAGES.get("pl") == "Polski")
check("P2 stesse voci dell'inglese, nessuna in più e nessuna in meno", set(pl) == set(en),
      (len(set(en) - set(pl)), len(set(pl) - set(en))))
d = difetti(pl)
check("P3 in ogni voce segnaposto e tag HTML uguali all'originale, nessuna voce vuota", not d, d[:5])
i18n.set_language("pl")
check("P4 il catalogo si carica tutto e traduce", len(i18n._catalog) == len(pl) and i18n.tr("Salva") == "Zapisz"
      and i18n.tr("Nodi selezionati: {0}", 3) == "Zaznaczone węzły: 3")
check("P5 «Unisci nodi» e «Collega nodi» hanno nomi diversi (sono due comandi diversi nello stesso menu)",
      pl["Unisci nodi"] != pl["Collega nodi"] and pl["Nodi uniti"] != pl["Nodi collegati"])
lettere = set("ąćęłńóśźż")
check("P6 il testo è polacco davvero (lettere polacche in almeno metà delle voci lunghe)",
      sum(1 for v in pl.values() if len(v) > 40 and lettere & set(v.lower())) > 0.5 * sum(1 for v in pl.values() if len(v) > 40))

print("N. Nomi corti sotto le icone")
check("N1 una colonna in più per il polacco, in ogni comando", "pl" in cmd_labels.LANGS  # 0.23.19: dopo c'è il russo
      and all(len(v) == len(cmd_labels.LANGS) for v in cmd_labels.SHORT.values()))
corti = cmd_labels.short_names("pl")
check("N2 nomi corti polacchi: mai vuoti, al massimo 12 lettere", all(0 < len(v) <= 12 for v in corti.values()),
      [v for v in corti.values() if not 0 < len(v) <= 12])
check("N3 sono in polacco e non la copia dell'inglese", corti["save"] == "Zapisz" and corti["undo"] == "Cofnij"
      and sum(1 for k, v in corti.items() if v == cmd_labels.short_names("en")[k]) < 15)
check("N4 le altre lingue non sono cambiate", cmd_labels.short_names("de")["save"] == "Sichern"
      and cmd_labels.short_names("it")["undo"] == "Annulla" and cmd_labels.short_names("xx") == cmd_labels.short_names("en"))

print("D. Data e numeri")
data = dialogs_novita.data_in_lettere(datetime.date(2026, 12, 2), "pl")
check("D1 la data in lettere è in polacco, mai «2/12/2026»", "grud" in data.lower() and "2026" in data and "/" not in data, data)
check("D2 in tedesco e in inglese come prima", dialogs_novita.data_in_lettere(datetime.date(2026, 12, 2), "de") == "2. Dezember 2026"
      and dialogs_novita.data_in_lettere(datetime.date(2026, 12, 2), "en") == "2 December 2026")
src = open(os.path.join(ROOT, "freelasercut", "ui", "dialogs_textpath.py"), encoding="utf-8").read()
check("D3 in polacco i decimali si scrivono con la virgola", '"de", "pl"' in src)  # 0.23.19: dopo c'è il russo

print("F. Guasto messo apposta")
rotto = dict(pl)
rotto["Nodi selezionati: {0}"] = "Zaznaczone węzły"  # segnaposto perso
check("F1 una voce senza il suo segnaposto → P3 se ne accorge", [x[0] for x in difetti(rotto)] == ["segnaposto"])

ok = sum(results)
print(f"\n{ok}/{len(results)} controlli superati")
sys.stdout.flush()
os._exit(0 if ok == len(results) else 1)
