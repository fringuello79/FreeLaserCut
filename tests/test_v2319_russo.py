# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19: russo (traduzione di Halantar-git, PR #45; integrata il 18/12/2026).

Oltre al catalogo (controllato da test_v06 come le altre lingue) qui si controlla quello che una lingua nuova tocca
fuori dal catalogo: segnaposto e tag HTML uguali all'originale in ogni voce, nomi corti sotto le icone, data in
lettere, virgola decimale, che due comandi diversi non abbiano lo stesso nome e che ogni comando citato fra «» nei testi
abbia lo stesso nome del pulsante.
P. Catalogo.   N. Nomi corti.   D. Data e numeri.   F. Guasto messo apposta.
Uso: python tests/test_v2319_russo.py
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


def difetti(ru):
    """Voci del catalogo con segnaposto o tag HTML diversi dall'originale, o vuote."""
    out = []
    for k, v in ru.items():
        if not isinstance(v, str) or not v.strip():
            out.append(("vuota", k))
        elif sorted(SEGN.findall(k)) != sorted(SEGN.findall(v)):
            out.append(("segnaposto", k))
        elif sorted(t.lower() for t in TAG.findall(k)) != sorted(t.lower() for t in TAG.findall(v)):
            out.append(("tag", k))
    return out


def richiami(cat):
    """Comandi citati fra «» nella chiave italiana che nella traduzione non hanno il nome del pulsante."""
    out = []
    for k, v in cat.items():
        for q in re.findall(r"«([^«»]{2,40})»", k):
            if q in cat and cat[q].rstrip("…").lower() not in v.lower():
                out.append((q, k[:50]))
    return out


# comandi che una volta avevano un nome diverso fra pulsante e testi (tenuti a vista)
RICHIAMI_CONTROLLATI = ("Leggi dalla macchina", "Partenza", "Continuo", "Vai a", "Posiziona laser", "Esporta SVG",
                        "Cerca di nuovo le porte USB", "Salva G-code", "Mostra gli altri piani", "Nome per i ringraziamenti")

print("P. Catalogo")
ru, en = cat("ru"), cat("en")
check("P1 il russo è fra le lingue, con il suo nome", i18n.LANGUAGES.get("ru") == "Русский")
check("P2 stesse voci dell'inglese, nessuna in più e nessuna in meno", set(ru) == set(en),
      (len(set(en) - set(ru)), len(set(ru) - set(en))))
d = difetti(ru)
check("P3 in ogni voce segnaposto e tag HTML uguali all'originale, nessuna voce vuota", not d, d[:5])
check("P4 in ogni voce lo stesso numero di a capo dell'originale", all(k.count("\n") == v.count("\n") for k, v in ru.items()),
      [k[:40] for k, v in ru.items() if k.count("\n") != v.count("\n")][:3])
i18n.set_language("ru")
check("P5 il catalogo si carica tutto e traduce", len(i18n._catalog) == len(ru) and i18n.tr("Salva") == "Сохранить"
      and i18n.tr("Nodi selezionati: {0}", 3) == "Выделено узлов: 3")
cir = re.compile("[А-Яа-яЁё]")
lunghe = [v for v in ru.values() if len(v) > 40]
check("P6 il testo è russo davvero (cirillico in tutte le voci lunghe tranne i comandi da scrivere)",
      sum(1 for v in lunghe if cir.search(v)) >= len(lunghe) - 3, [v[:40] for v in lunghe if not cir.search(v)][:4])
diversi = [("Unisci nodi", "Collega nodi"), ("Nodi uniti", "Nodi collegati"), ("Separa", "Scomponi"),
           ("Forbici", "Ritaglia"), ("Giri", "Rotazioni"), ("Riposo", "In attesa"), ("Extra", "Avanzate")]
check("P7 comandi diversi hanno nomi diversi (stesso menu o stessa finestra)", all(ru[a] != ru[b] for a, b in diversi),
      [(a, b) for a, b in diversi if ru[a] == ru[b]])
r = [x for x in richiami(ru) if x[0] in RICHIAMI_CONTROLLATI]
check("P8 i testi che citano un pulsante lo chiamano come il pulsante", not r, r[:5])
check("P9 una sola parola per «macchina» (станок) e per la Lucciola (Светлячок)",
      not any("машин" in v.lower() or "Firefly" in v for v in ru.values()),
      [v[:50] for v in ru.values() if "машин" in v.lower() or "Firefly" in v][:3])
check("P10 Lucio si scrive come si pronuncia in italiano (Лучо)", not any("Лусио" in v for v in ru.values()))
nov = json.load(open(os.path.join(ROOT, "freelasercut", "locale", "novita", "ru.json"), encoding="utf-8"))
nov_en = json.load(open(os.path.join(ROOT, "freelasercut", "locale", "novita", "en.json"), encoding="utf-8"))
check("P11 titoli delle novità: tutti tradotti in russo", set(nov) == set(nov_en)
      and all(cir.search(v) or v == nov_en[k] for k, v in nov.items()),  # i nomi di macchina restano come sono
      len(set(nov_en) - set(nov)))
check("P12 «Forme: frecce, …» passa da tr() ed è tradotta in tutte le lingue",
      all(cat(l).get("Forme: frecce, cuore, scudo, medaglia, ingranaggio…") for l in i18n.LANGUAGES if l != "it")
      and 'tr("Forme: frecce' in open(os.path.join(ROOT, "freelasercut", "ui", "main_window.py"), encoding="utf-8").read())

print("N. Nomi corti sotto le icone")
check("N1 una colonna in più per il russo, in ogni comando", cmd_labels.LANGS[-1] == "ru"
      and all(len(v) == len(cmd_labels.LANGS) for v in cmd_labels.SHORT.values()))
corti = cmd_labels.short_names("ru")
check("N2 nomi corti russi: mai vuoti, al massimo 12 lettere", all(0 < len(v) <= 12 for v in corti.values()),
      [v for v in corti.values() if not 0 < len(v) <= 12])
check("N3 sono in russo e non la copia dell'inglese", corti["save"] == "Сохр." and corti["undo"] == "Отмена"
      and sum(1 for k, v in corti.items() if v == cmd_labels.short_names("en")[k]) < 3)
check("N4 le altre lingue non sono cambiate", cmd_labels.short_names("pl")["save"] == "Zapisz"
      and cmd_labels.short_names("de")["save"] == "Sichern" and cmd_labels.short_names("xx") == cmd_labels.short_names("en"))

print("D. Data e numeri")
data = dialogs_novita.data_in_lettere(datetime.date(2026, 12, 2), "ru")
check("D1 la data in lettere è in russo, al genitivo, mai «2/12/2026»", data == "2 декабря 2026", data)
check("D2 polacco, tedesco e inglese come prima", dialogs_novita.data_in_lettere(datetime.date(2026, 12, 2), "de") == "2. Dezember 2026"
      and dialogs_novita.data_in_lettere(datetime.date(2026, 12, 2), "en") == "2 December 2026"
      and "grud" in dialogs_novita.data_in_lettere(datetime.date(2026, 12, 2), "pl").lower())
src = open(os.path.join(ROOT, "freelasercut", "ui", "dialogs_textpath.py"), encoding="utf-8").read()
check("D3 in russo i decimali si scrivono con la virgola", '"pl", "ru")' in src)

print("F. Guasti messi apposta")
rotto = dict(ru)
rotto["Nodi selezionati: {0}"] = "Выделено узлов"  # segnaposto perso
check("F1 una voce senza il suo segnaposto → P3 se ne accorge", [x[0] for x in difetti(rotto)] == ["segnaposto"])
rotto = dict(ru)
rotto["Leggi dalla macchina"] = "Прочитать со станка"  # pulsante rinominato senza i testi
check("F2 un pulsante rinominato senza toccare i testi che lo citano → P8 se ne accorge",
      any(q == "Leggi dalla macchina" for q, _ in richiami(rotto)))

ok = sum(results)
print(f"\n{ok}/{len(results)} controlli superati")
sys.stdout.flush()
os._exit(0 if ok == len(results) else 1)
