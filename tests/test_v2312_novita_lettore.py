# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — «Novità delle versioni» (chiesta da Ale il 5/12/2026): il lettore del CHANGELOG.

Senza finestre. Il lettore (`freelasercut/novita.py`) trasforma il CHANGELOG in versioni e voci (titolo, credito,
testo, sicurezza) e non deve mai dare un errore, qualunque cosa ci sia nel file.

A. il CHANGELOG vero: versioni, conteggi contati in modo indipendente, titoli e crediti di una versione intera
B. forme del file: fine riga, BOM, vuoto, paragrafi, senza grassetto, parentesi che non sono crediti, date, doppioni,
   disordine, byte non validi, file enorme
C. dove sta il file nei quattro prodotti, e gli script di costruzione lo mettono lì
D. che cosa mostrare: nuove per te, solo le principali, ricerca
X. guasti messi apposta
Uso: python tests/test_v2312_novita_lettore.py
"""
import datetime
import os
import re
import sys
import tempfile
import time

TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(TMP, "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


from freelasercut import novita as N  # noqa: E402

VERO = os.path.join(ROOT, "CHANGELOG.md")
testo_vero = open(VERO, encoding="utf-8").read()

# ====================================================================== A. il CHANGELOG vero
print("--- A. CHANGELOG vero")
t0 = time.perf_counter()
vs, motivo = N.carica(VERO)
dt = time.perf_counter() - t0
intestazioni = re.findall(r"^## (\d+\.\d+(?:\.\d+)?)", testo_vero, re.M)
check("A1 tutte le versioni del file, nessuna in più", motivo == "" and [v.nome for v in vs] == intestazioni
      and len(vs) >= 123, (len(vs), len(intestazioni)))
check("A2 dalla più recente, senza numeri ripetuti", [v.numero for v in vs] == sorted({v.numero for v in vs},
                                                                                     reverse=True))
check("A3 leggere e capire tutto il file costa poco (meno di 0,3 s anche su un computer lento)", dt < 0.3, round(dt, 3))


def conto_indipendente(nome):
    """Voci di una versione contate a modo suo: righe che cominciano con «- » in prima colonna; se la versione non
    ne ha, paragrafi separati da una riga vuota."""
    m = re.search(r"^## " + re.escape(nome) + r"\b[^\n]*\n(.*?)(?=^## |\Z)", testo_vero, re.M | re.S)
    corpo = m.group(1)
    trattini = len(re.findall(r"^- ", corpo, re.M))
    return trattini or len([p for p in re.split(r"\n\s*\n", corpo.strip()) if p.strip()])


SOLO_TRATTINI = [v for v in vs if v.nome.startswith(("0.23.", "0.22.1")) and v.nome not in ("0.23.0",)]
diversi = [(v.nome, len(v.voci), conto_indipendente(v.nome)) for v in SOLO_TRATTINI
           if len(v.voci) != conto_indipendente(v.nome)]
check(f"A4 numero di voci uguale a un conteggio indipendente ({len(SOLO_TRATTINI)} versioni scritte a trattini)",
      len(SOLO_TRATTINI) >= 10 and not diversi, diversi)
per_nome = {v.nome: v for v in vs}
check("A5 le versioni fino alla 0.23.11 hanno le voci di quando sono uscite (17, 13, 12, 6, 11, 9, 9, 3, 7, 3)",
      [len(per_nome[n].voci) for n in ("0.23.11", "0.23.10", "0.23.9", "0.23.8", "0.23.7", "0.23.6", "0.23.5", "0.23.4",
                                       "0.23.3", "0.23.2")] == [17, 13, 12, 6, 11, 9, 9, 3, 7, 3])
v = per_nome["0.23.11"]
ATTESE = [("Google Drive per tutti", ""), ("Anteprima uguale al percorso vero, anche con le zone vietate", ""),
          ("Collegati al simulatore te ne accorgi", "rapporto da una Sculpfun S30"),
          ("Testo su tracciato senza lettere deformate", "segnalato da Evoluzione2"),
          ("Misura che si attacca al bordo e a squadra", ""),
          ("Incastri: la fessura si allarga fino all'imbocco", "segnalato da Schivo"),
          ("Dove va la testa dopo l'homing", "chiesto da Roberto C."),
          ("Ortur R2. Riconosciuta dalla scheda.", "rapporti di Jens")]
check("A6 versione 0.23.11: titoli e crediti delle prime otto voci, uno per uno; data 2 dicembre 2026",
      [(x.mostrato, x.credito_it()) for x in v.voci[:8]] == ATTESE and v.data == datetime.date(2026, 12, 2),
      [(x.mostrato, x.credito_it()) for x in v.voci[:8]])
check("A7 il testo della voce è quello del file, intero (serve al dettaglio)",
      all(x.testo and x.testo in testo_vero for x in v.voci) and v.voci[3].testo.startswith("**Testo su tracciato"))
check("A8 versione a paragrafi (0.23.0): quattro voci con titolo e credito",
      [(x.mostrato, x.credito_it()) for x in per_nome["0.23.0"].voci][:2] ==
      [("Configurazione guidata: l'angolo dello 0 che scegli non si perde più", "rapporto di Roberto, Falcon A1"),
       ("Il pulsante Aria funziona anche durante il lavoro", "rapporto di Marcello, Sculpfun S9")]
      and len(per_nome["0.23.0"].voci) == 4)
v229 = per_nome["0.22.9"]
check("A9 versione mista (0.22.9): i trattini sotto un paragrafo restano dentro la sua voce; la riga in inglese si vede",
      len(v229.voci) == 6 and v229.voci[1].titolo == "K40 con la scheda originale M2 Nano"
      and v229.voci[1].testo.count("\n- ") == 6 and v229.voci[0].mostrato.startswith("Free K40 laser software"),
      [(x.titolo[:30], x.testo.count("\n- ")) for x in v229.voci])
check("A10 versioni vecchie senza data e senza grassetto: si vedono con la prima frase, mai scartate",
      per_nome["0.5.0"].data is None and len(per_nome["0.5.0"].voci) == 1 and not per_nome["0.5.0"].voci[0].ha_titolo
      and per_nome["0.5.0"].voci[0].mostrato.startswith("Barra numerica compatta")
      and len(per_nome["0.5.0"].voci[0].mostrato) <= N.TITOLO_MAX and all(len(x.voci) >= 1 for x in vs))
lunghi = [(x.nome, y.mostrato) for x in vs for y in x.voci if len(y.mostrato) > N.TITOLO_MAX or not y.mostrato.strip()]
check("A11 nessuna riga dell'elenco è vuota o più lunga di 90 caratteri", not lunghi, lunghi[:3])
sporchi = [(x.nome, y.mostrato) for x in vs[:14] for y in x.voci if "**" in y.mostrato or "](" in y.mostrato]
check("A12 nei titoli non restano segni del Markdown (grassetti, collegamenti)", not sporchi, sporchi[:3])
crediti = [(x.nome, y.credito) for x in vs for y in x.voci if y.credito]
check("A13 i crediti sono solo formule dell'elenco chiuso, con un nome dopo (almeno 39 nelle ultime 14 versioni)",
      sum(1 for x in vs[:14] for y in x.voci if y.credito) >= 39
      and all(c[0] in {f for _c, f in N.FORMULE} and c[1].strip() for _n, c in crediti))
non = next(y for x in vs for y in x.voci if y.titolo == "Progetti con valori impossibili nei livelli")
check("A14 una parentesi che non è un credito («(intervallo zero, velocità zero…)») non lo diventa",
      non.credito is None and "(intervallo zero" in non.testo)

# ====================================================================== B. forme del file
print("--- B. forme del file")
BASE = ("# Novità di FreeLaserCut\n\n## 1.2.3 — 5/12/2026\n- **Sicurezza: Stop e subito Avvia.** (segnalato da Anna, con "
        "un video) Ora aspetta.\n- **Catalogo:** due modelli nuovi. E altro.\n- Voce senza grassetto. Seconda frase.\n"
        "- **Con [un collegamento](https://esempio.it) dentro** (versione con le parentesi) testo.\n\n## 1.2.2 — 4/12/2026\n"
        "- **Una sola.** Fine.\n")
b = N.leggi(BASE)
check("B1 file di prova: due versioni, quattro voci e una", [(x.nome, len(x.voci)) for x in b] == [("1.2.3", 4),
                                                                                                   ("1.2.2", 1)])
s = b[0].voci[0]
check("B2 voce di sicurezza riconosciuta; credito con la virgola tenuto intero",
      s.sicurezza and s.credito_it() == "segnalato da Anna, con un video" and not b[0].voci[1].sicurezza
      and b[0].ha_sicurezza() and not b[1].ha_sicurezza(), (s.sicurezza, s.credito))
check("B3 titolo di una parola: la riga mostra anche la prima frase", b[0].voci[1].mostrato == "Catalogo: due modelli nuovi."
      and b[0].voci[1].titolo == "Catalogo", b[0].voci[1].mostrato)
check("B4 voce senza grassetto: la prima frase fa da titolo", b[0].voci[2].mostrato == "Voce senza grassetto."
      and not b[0].voci[2].ha_titolo)
check("B5 collegamento nel titolo: resta il testo; la parentesi qualsiasi non è un credito",
      b[0].voci[3].mostrato == "Con un collegamento dentro" and b[0].voci[3].credito is None
      and "https://esempio.it" in b[0].voci[3].testo, (b[0].voci[3].mostrato, b[0].voci[3].credito))


def forma(x):
    return [(v.nome, v.data, [(y.mostrato, y.credito, y.sicurezza, y.testo) for y in v.voci]) for v in x]


check("B6 fine riga di Windows, del vecchio Mac e segno iniziale (BOM): stesso risultato",
      forma(N.leggi(BASE.replace("\n", "\r\n"))) == forma(b) == forma(N.leggi(BASE.replace("\n", "\r")))
      == forma(N.leggi("﻿" + BASE)))
check("B7 file vuoto, solo il titolo, solo spazi, niente testo: nessuna versione, nessun errore",
      N.leggi("") == [] and N.leggi("# Novità di FreeLaserCut\n") == [] and N.leggi("   \n\n") == []
      and N.leggi(None) == [] and N.leggi(12345) == [] and N.leggi(b"## 1.0.0") == [])
check("B8 versione senza voci: c'è, vuota", [(x.nome, len(x.voci)) for x in N.leggi("## 2.0.0 — 1/1/2027\n\n## 1.9.9\n- a\n")]
      == [("2.0.0", 0), ("1.9.9", 1)])
date = N.leggi("## 3.0.0 — 31/2/2027\n- a\n## 2.9.0 — domani\n- a\n## 2.8.0 «Nome» — 19/11/2026\n- a\n## 2.7\n- a\n"
               "## 2.6.0 - 7/1/2027\n- a\n")
check("B9 date: impossibile o scritta male = senza data; con un nome fra «» o con il trattino corto la data si legge; "
      "versione di due numeri", [(x.nome, x.data) for x in date] ==
      [("3.0.0", None), ("2.9.0", None), ("2.8.0", datetime.date(2026, 11, 19)), ("2.7", None),
       ("2.6.0", datetime.date(2027, 1, 7))], [(x.nome, x.data) for x in date])
doppio = N.leggi("## 1.0.0 — 1/1/2026\n- prima\n## 1.1.0\n- altra\n## 1.0.0 — 2/1/2026\n- seconda\n## 0.9.0\n- vecchia\n"
                 "## 1.2.0\n- nuova\n")
check("B10 due volte lo stesso numero: una versione sola con tutte le voci; file in disordine: comunque dalla più recente",
      [(x.nome, [y.mostrato for y in x.voci]) for x in doppio] ==
      [("1.2.0", ["nuova"]), ("1.1.0", ["altra"]), ("1.0.0", ["prima", "seconda"]), ("0.9.0", ["vecchia"])],
      [(x.nome, [y.mostrato for y in x.voci]) for x in doppio])
altro = N.leggi("## Note generali\n- non è una versione\n## 1.0.0\n- vera\n# Altro capitolo\n- nemmeno questa\n")
check("B11 un titolo che non è una versione: quello che segue non finisce in nessuna versione",
      [(x.nome, [y.mostrato for y in x.voci]) for x in altro] == [("1.0.0", ["vera"])])
p_rotto = os.path.join(TMP, "rotto.md")
open(p_rotto, "wb").write(b"# Novit\xe0 \xff\xfe\n## 1.0.0 \x97 1/1/2026\n- **Titolo \xff rotto.** testo \x80\n- seconda\n")
rotto, m_rotto = N.carica(p_rotto)
check("B12 byte non validi: si legge lo stesso, due voci, nessun errore", m_rotto == "" and len(rotto) == 1
      and len(rotto[0].voci) == 2, (m_rotto, rotto))
p_grande = os.path.join(TMP, "grande.md")
with open(p_grande, "wb") as fh:
    fh.write(b"# Novit\xc3\xa0 di FreeLaserCut\n\n## 9.9.9 \xe2\x80\x94 1/1/2030\n- **Prima.** ok\n")
    riga = b"- " + b"x" * 1022 + b"\n"
    for _ in range(50 * 1024):
        fh.write(riga)
t0 = time.perf_counter()
grande, m_grande = N.carica(p_grande)
dt = time.perf_counter() - t0
check("B13 file da 50 MB: si ferma al tetto di lettura (8 MB), niente errore e niente attesa lunga",
      m_grande == "" and grande[0].nome == "9.9.9" and 7000 < len(grande[0].voci) < 8300 and dt < 5.0,
      (m_grande, len(grande[0].voci) if grande else 0, round(dt, 2)))
check("B14 file che non c'è, cartella al posto del file, file vuoto: elenco vuoto con il motivo, mai un errore",
      N.carica(os.path.join(TMP, "non_esiste.md")) == ([], "manca") and N.carica(TMP) == ([], "manca")
      and (open(os.path.join(TMP, "vuoto.md"), "w").close(), N.carica(os.path.join(TMP, "vuoto.md")))[1] == ([], "vuoto"))
strane = N.leggi("## 1.0.0\n- **\n- ****\n- ** **\n- (\n- **Titolo** (segnalato da \n- **A** (segnalato da )\n-\n- \n"
                 "  rientrata senza voce\n\n\tcon la tabulazione\n- **Ultima.** ((doppia) parentesi) fine\n")
check("B15 voci scritte a metà (grassetto non chiuso, parentesi non chiusa, trattino vuoto): nessun errore, nessun "
      "credito inventato", len(strane) == 1 and all(y.credito is None for y in strane[0].voci)
      and strane[0].voci[-1].titolo == "Ultima", [(y.mostrato, y.credito) for y in strane[0].voci] if strane else None)
check("B16 numeri di versione: «0.23.11», «v0.23.12», «0.23.12-pre», «1.0»; niente per i testi qualsiasi",
      N.numero("0.23.11") == (0, 23, 11) and N.numero("v0.23.12") == (0, 23, 12) and N.numero("0.23.12-pre") == (0, 23, 12)
      and N.numero("1.0") == (1, 0, 0) and N.numero("abc") is None and N.numero("") is None and N.numero(None) is None
      and N.numero("999999999.1.1") is None)

# ====================================================================== C. dove sta il file
print("--- C. dove sta il file")


def finto(*pezzi_programma, changelog):
    base = tempfile.mkdtemp(dir=TMP)
    prog = os.path.join(base, *pezzi_programma)
    os.makedirs(prog)
    dove = os.path.join(base, *changelog)
    os.makedirs(os.path.dirname(dove), exist_ok=True)
    with open(dove, "w", encoding="utf-8") as fh:
        fh.write(BASE)
    return prog, dove


for nome, prog, cl in (("sorgente", ("repo", "freelasercut"), ("repo", "CHANGELOG.md")),
                       ("Windows e Store", ("FreeLaserCut", "app", "freelasercut"), ("FreeLaserCut", "CHANGELOG.md")),
                       ("AppImage", ("usr", "app", "freelasercut"), ("usr", "share", "doc", "freelasercut", "CHANGELOG.md")),
                       ("Mac", ("FLC.app", "Contents", "Resources", "lib", "python3.13", "site-packages", "freelasercut"),
                        ("FLC.app", "Contents", "Resources", "CHANGELOG.md")),
                       ("Mac, librerie in Frameworks", ("FLC.app", "Contents", "Frameworks", "lib", "python3.13",
                                                        "site-packages", "freelasercut"),
                        ("FLC.app", "Contents", "Resources", "CHANGELOG.md"))):
    prog, dove = finto(*prog, changelog=cl)
    check(f"C1 {nome}: il file si trova", N.trova_file(prog) == dove, (N.trova_file(prog), dove))
check("C2 dal sorgente vero si trova il CHANGELOG del repository", N.trova_file() == VERO)
prog, dove = finto("x", "app", "freelasercut", changelog=("x", "CHANGELOG.md"))
open(dove, "w", encoding="utf-8").write("# Changelog di un altro programma\n## 1.0.0\n- non nostro\n")
check("C3 un CHANGELOG di qualcun altro in una cartella sopra non viene preso per il nostro", N.trova_file(prog) is None)
prog = os.path.join(tempfile.mkdtemp(dir=TMP), "a", "freelasercut")
os.makedirs(prog)
check("C4 nessun file da nessuna parte: None, e la lettura dice «manca»", N.trova_file(prog) is None)
for script, destinazione in (("prepara_installer.py", 'shutil.copy2(os.path.join(ROOT, f), STAGE)'),
                             ("prepara_appimage.py", 'doc = os.path.join(usr, "share", "doc", "freelasercut")'),
                             ("prepara_mac.py", 'shutil.copy2(os.path.join(ROOT, f), res)')):
    src = open(os.path.join(ROOT, "build", script), encoding="utf-8").read()
    check(f"C5 {script}: il CHANGELOG viene copiato dove il programma lo cerca",
          '"CHANGELOG.md"' in src and destinazione in src)
src = open(os.path.join(ROOT, "build", "prepara_installer.py"), encoding="utf-8").read()
check("C6 Windows: il programma sta in «app\\freelasercut», una cartella sotto il CHANGELOG",
      'os.path.join(STAGE, "app", "freelasercut")' in src
      and 'File "stage\\CHANGELOG.md"' in open(os.path.join(ROOT, "build", "installer.nsi"), encoding="utf-8").read())

# ====================================================================== D. che cosa mostrare
print("--- D. che cosa mostrare")
check("D1 nuove per te: quelle dopo l'ultima vista e non oltre quella installata",
      [x.nome for x in N.nuove_per(vs, (0, 23, 8), (0, 23, 11))] == ["0.23.11", "0.23.10", "0.23.9"]
      and N.nuove_per(vs, (0, 23, 11), (0, 23, 11)) == [] and N.nuove_per(vs, None, (0, 23, 11)) == []
      and N.nuove_per(vs, (0, 23, 12), (0, 23, 11)) == [] and N.nuove_per(vs, (0, 23, 8), None) == [])
check("D2 solo le principali: le prime due voci più quelle di sicurezza, nell'ordine del file",
      [y.titolo for y in N.principali(b[0])] == ["Sicurezza: Stop e subito Avvia", "Catalogo"]
      and len(N.principali(per_nome["0.23.11"])) == 2)
sic = N.leggi("## 1.0.0\n- a\n- b\n- c\n- **Sicurezza: in fondo.** x\n- d\n")[0]
check("D3 …una voce di sicurezza in fondo all'elenco resta sempre fra le principali",
      [y.mostrato for y in N.principali(sic)] == ["a", "b", "Sicurezza: in fondo"])
k40 = N.cerca(vs, "k40")
check("D4 cerca «k40»: solo voci che ne parlano, in più versioni; maiuscole e accenti non contano",
      len(k40) >= 8 and all("k40" in N.senza_accenti(y.mostrato + y.testo) for _v, voci in k40 for y in voci)
      and forma([x for x, _ in N.cerca(vs, "K40")]) == forma([x for x, _ in k40])
      and len(N.cerca(vs, "piu sicuro")) >= 1 and N.cerca(vs, "PIÙ SICURO")[0][1][0].mostrato
      == N.cerca(vs, "piu sicuro")[0][1][0].mostrato)
check("D5 cerca un nome: le voci con quel credito; due parole: devono esserci tutte e due",
      any(y.credito and "Evoluzione2" in y.credito[1] for _v, voci in N.cerca(vs, "evoluzione2") for y in voci)
      and all("schivo" in N.senza_accenti(y.credito_it() + y.testo) and "incastri" in N.senza_accenti(y.mostrato + y.testo)
              for _v, voci in N.cerca(vs, "schivo incastri") for y in voci) and len(N.cerca(vs, "schivo incastri")) >= 1)
check("D6 parola che non c'è: niente; casella vuota: tutto", N.cerca(vs, "xyzzyplugh") == []
      and sum(len(voci) for _v, voci in N.cerca(vs, "  ")) == sum(len(x.voci) for x in vs))
check("D7 la ricerca guarda anche il titolo tradotto", len(N.cerca(b, "safety", tradotto=lambda voce: "Safety: stop"
                                                                    if voce.sicurezza else "")) == 1)

# ====================================================================== X. guasti messi apposta
print("--- X. guasti")
vera = N._voci
N._voci = lambda righe: vera(righe)[:-1]
g = N.leggi(testo_vero)
N._voci = vera
check("X1 guasto «il lettore salta l'ultima voce di ogni versione»: A4 lo vede",
      any(len(x.voci) != conto_indipendente(x.nome) for x in g if x.nome.startswith("0.23.") and x.nome != "0.23.0"))
vere = N.FORMULE
N.FORMULE = tuple((f"{chr(c)}", "segnalato da {0}") for c in range(ord("a"), ord("z") + 1))
g = N.leggi(testo_vero)
N.FORMULE = vere
check("X2 guasto «credito preso da una parentesi qualsiasi»: A14 lo vede",
      next(y for x in g for y in x.voci if y.titolo == "Progetti con valori impossibili nei livelli").credito is not None)
vero_leggi = N._leggi
N._leggi = lambda testo: (_ for _ in ()).throw(RuntimeError("rotto"))
ok_guasto = N.leggi(BASE) == [] and N.carica(VERO) == ([], "vuoto")
N._leggi = vero_leggi
check("X3 guasto «il lettore va in errore»: chi lo chiama riceve un elenco vuoto, mai l'eccezione", ok_guasto)

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
