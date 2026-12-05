# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.6 (PeterZ, 27/11/2026): i materiali della libreria nella lingua dell'interfaccia.

Prima i nomi e le note delle tabelle (Longer B1 40W, Sculpfun E1, iCube Ultra) si vedevano in italiano in tutte le
lingue. Ora si mostrano tradotti, ma i dati restano in italiano: chiavi, voci salvate dall'utente, operazione
(«incisione»/«taglio»), comandi da Claude.
Prove: (A) traduzioni di tutti i testi delle tabelle; (B) la libreria in inglese: albero, ricerca nelle due lingue,
operazione, titolo, nota, fonte; (C) modificare e salvare senza doppioni, voce propria com'è scritta, operazione
salvata come dato; (D) applicare al livello e test materiale; (E) in italiano tutto come prima;
(F) difetti rimessi apposta.
Uso: python tests/test_v236_materiali_lingue.py [classica|banco]
"""
import json
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from freelasercut import i18n  # noqa: E402
from freelasercut.core import materials as mats  # noqa: E402
from freelasercut.core.document import CutSettings  # noqa: E402
from freelasercut.ui import dialogs_materials as dm  # noqa: E402

# ====================================================================== A. traduzioni
print("--- A. traduzioni dei testi delle tabelle")
testi = {t for t in mats.table_texts() if t not in ("MDF",) and not t.startswith(("Longer", "Personale", "AlgoLaser"))}  # marche: restano com'erano
check("A ci sono i testi delle tabelle (nomi, note, fonti)", len(testi) >= 40, len(testi))
mancano = []
for lang in ("en", "es", "fr", "pt"):
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lang + ".json"), encoding="utf-8"))
    mancano += [(lang, t) for t in sorted(testi) if not cat.get(t)]
check("A ogni testo tradotto in inglese, spagnolo, francese e portoghese", not mancano, mancano[:5])

# ====================================================================== B. libreria in inglese
print("--- B. libreria in inglese")
i18n.set_language("en")
d = dm.MaterialLibraryDialog(CutSettings(0))
gruppi = [d.tree.topLevelItem(i).text(0) for i in range(d.tree.topLevelItemCount())]
check("B nell'albero i materiali in inglese («Pine», «Basswood (linden)»)",
      "Pine" in gruppi and "Basswood (linden)" in gruppi, gruppi[:8])
rimasti = [g for g in gruppi if g in testi and i18n.tr(g) != g]  # «Denim (jeans)» è uguale in inglese
check("B nessun nome italiano delle tabelle rimasto nell'albero", not rimasti, rimasti[:5])
d.search.setText("pine")
check("B la ricerca trova «pine»", d.tree.topLevelItemCount() == 1 and d.tree.topLevelItem(0).text(0) == "Pine")
d.search.setText("pino")
check("B …e anche il nome italiano «pino»", d.tree.topLevelItemCount() == 1)
d.search.setText("cut 3")
check("B la ricerca capisce l'operazione nella lingua («cut 3»)", d.tree.topLevelItemCount() >= 1)
d.search.setText("specchio")
g = d.tree.topLevelItem(0)
d.tree.setCurrentItem(g.child(0))
m = d._current()
check("B titolo tradotto «Mirror — Engraving»", d.title.text() == "Mirror — Engraving", d.title.text())
check("B nota tradotta nella casella e nel suggerimento", d.e_note.text() == "On the painted back"
      and g.child(0).toolTip(0) == "On the painted back", d.e_note.text())
check("B operazione mostrata «Engraving», dato «incisione»",
      d.e_op.currentText() == "Engraving" and d.e_op.currentData() == "incisione")
check("B la voce resta italiana dentro (nome, chiave)",
      m.name == "Specchio" and m.key() == ("specchio", "incisione", 0))

# ====================================================================== C. modificare e salvare
print("--- C. modificare e salvare")
d.e_power.setValue(55)
d._save()
user = mats.load_user()
check("C salvata con il nome originale: niente doppione nella libreria",
      len(user) == 1 and user[0].name == "Specchio" and user[0].note == "Sul retro verniciato", [u.name for u in user])
lib = [x for x in mats.library() if x.key() == ("specchio", "incisione", 0)]
check("C nella libreria una sola voce «Specchio» (quella tua, 55 %)",
      len(lib) == 1 and lib[0].power == 55)
raw = json.load(open(mats.user_path(), encoding="utf-8"))
check("C nel file l'operazione resta «incisione»", raw[0]["operation"] == "incisione")
d.search.setText("specchio")
d.tree.setCurrentItem(d.tree.topLevelItem(0).child(0))
d.e_name.setText("Specchio del bagno")
d.e_op.setCurrentIndex(d.e_op.findData("taglio"))
d._save()
nuova = [u for u in mats.load_user() if u.name == "Specchio del bagno"]
check("C un nome scritto da te resta com'è, operazione salvata come dato «taglio»",
      len(nuova) == 1 and nuova[0].operation == "taglio")
d.search.setText("bagno")
check("C la tua voce si vede com'è scritta", d.tree.topLevelItemCount() == 1
      and d.tree.topLevelItem(0).text(0) == "Specchio del bagno")
d.search.setText("")
d.layer.mode, d.layer.power_max = "line", 100
d._from_layer()
check("C «dal livello» sceglie l'operazione con il dato (linea al 100 % = taglio)", d.e_op.currentData() == "taglio"
      and d.e_op.currentText() == "Cut")

# ====================================================================== D. livello e test materiale
print("--- D. livello e test materiale")
cs = CutSettings(3)
cs.name = ""
pine = [x for x in mats.builtin() if x.name == "Pino" and x.operation == "taglio" and x.thickness == 15][0]
mats.apply_to_layer(pine, cs)
check("D nome del livello tradotto «Pine · Cut 15 mm»", cs.name == "Pine · Cut 15 mm", cs.name)
check("D etichetta dell'operazione tradotta", pine.label() == "Cut 15 mm" and mats.builtin()[0].label() == "Engraving")

# ====================================================================== E. italiano come prima
print("--- E. in italiano come prima")
i18n.set_language("it")
check("E in italiano nomi ed etichette identici a prima",
      pine.shown_name() == "Pino" and pine.label() == "Taglio 15 mm")
cs2 = CutSettings(4)
cs2.name = ""
mats.apply_to_layer(pine, cs2)
check("E nome del livello come prima «Pino · Taglio 15 mm»", cs2.name == "Pino · Taglio 15 mm", cs2.name)
d2 = dm.MaterialLibraryDialog(CutSettings(0))
check("E l'operazione si vede «Incisione»/«Taglio»", [d2.e_op.itemText(i) for i in range(2)] == ["Incisione", "Taglio"])
check("E voci della Sculpfun E1 con la fonte giusta (non «Tabella Tabella»)",
      mats.shown(mats.official("Sculpfun E1 12W")[0].source) == "Tabella Sculpfun E1")

# ====================================================================== F. difetti rimessi apposta
print("--- F. difetti rimessi apposta")
i18n.set_language("en")
vero = mats.shown
mats.shown = lambda t: t
cs3 = CutSettings(5)
cs3.name = ""
mats.apply_to_layer(pine, cs3)
mats.shown = vero
check("F senza traduzione dei nomi, la prova del livello lo vedrebbe", cs3.name != "Pine · Cut 15 mm")
vero_edited = dm.MaterialLibraryDialog.edited


def edited_senza_ritorno(self):
    from dataclasses import replace
    return replace(vero_edited(self), name=self.e_name.text().strip())


dm.MaterialLibraryDialog.edited = edited_senza_ritorno
os.remove(mats.user_path())
d3 = dm.MaterialLibraryDialog(CutSettings(0))
d3.search.setText("specchio")
d3.tree.setCurrentItem(d3.tree.topLevelItem(0).child(0))
d3._save()
dm.MaterialLibraryDialog.edited = vero_edited
doppi = [x for x in mats.library() if x.name in ("Specchio", "Mirror")]
check("F se si salvasse il nome tradotto, la prova dei doppioni lo vedrebbe", len(doppi) == 2,
      [x.name for x in doppi])

n_ok = sum(results)
print(f"\n{n_ok}/{len(results)} superati")
sys.exit(0 if n_ok == len(results) else 1)
