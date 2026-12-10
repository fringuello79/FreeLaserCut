# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.15: i dati della rete Wi-Fi non entrano nel rapporto per l'assistenza né in un profilo condiviso.

Alcune schede tengono i dati della rete fra le impostazioni numerate ($50–$59; GrblHAL $70–$79 e $300–$399).
`diag.sanitize`, da cui passa ogni testo del rapporto, toglie il valore di quelle impostazioni in ogni forma in cui
compaiono (resta il numero) e il nome della rete nei messaggi della scheda. L'esportazione del profilo (.flcprofile)
non scrive le impostazioni di rete e l'importazione le scarta.

Prove: (A) sanitize sui modi in cui le impostazioni compaiono, senza toccare le altre; (B) il riassunto e lo zip veri
(Classica o Banco) con una scheda che ha rete e password fra le impostazioni: i segreti non ci sono in nessun file,
il resto sì; (C) profilo condiviso; (D) guasto voluto.
Uso: python tests/test_v2315_rapporto_rete.py [classica|banco]
"""
import json
import os
import sys
import tempfile
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
UI = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_UI"] = UI
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
_T = tempfile.mkdtemp()
os.environ["APPDATA"] = _T
os.environ["XDG_CONFIG_HOME"] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication.instance() or QApplication([])
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Yes))

from freelasercut import diag, profile_share  # noqa: E402
from freelasercut.ui import main_window  # noqa: E402
from _uscita import esci  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


RETE, CHIAVE, OSPITE = "ReteDiProva Casa", "Segr3ta-9f2c,x}y", "incisore-di-prova"
SEGRETI = (RETE, CHIAVE, OSPITE, "87654321")

print("--- A. sanitize")
s = diag.sanitize
t = s(f" raw_settings = {{'32': '1', '51': 'MKS_DLC', '52': '87654321', '53': '{RETE}', '54': '{CHIAVE}', "
      f"'100': '80.000', '130': '450.000', '300': '{OSPITE}'}}")
check("A1 profilo («raw_settings»): i valori di $50–$59 e $300–$399 spariscono, anche con virgole e graffe dentro",
      not any(x in t for x in SEGRETI) and "MKS_DLC" not in t and t.count("'********'") == 5, t)
check("A2 …le altre impostazioni restano com'erano", "'32': '1'" in t and "'100': '80.000'" in t
      and "'130': '450.000'" in t)
t = s(f"< $53={RETE}\n< $54={CHIAVE}\n< $52=87654321\n< $130=450.000\n< $5=0\n< $32=1\n< $350={OSPITE}\n"
      "$J=G91 X10 F500\n< $110=36000.000")
check("A3 lettura di $$ e copie della scheda («$53=…»): valori tolti, il numero resta",
      not any(x in t for x in SEGRETI) and "$53=********" in t and "$54=********" in t and "$350=********" in t, t)
check("A4 …$130, $5, $32, $110 e i comandi restano com'erano", "$130=450.000" in t and "$5=0" in t and "$32=1" in t
      and "$J=G91 X10 F500" in t and "$110=36000.000" in t)
t = s(json.dumps({"53": RETE, "54": 12345, "130": "450", "77": True}))
check("A5 JSON (diari): valori tolti e il testo resta JSON valido", RETE not in t and "12345" not in t
      and json.loads(t) == {"53": "********", "54": "********", "130": "450", "77": "********"}, t)
t = s(f"[MSG:Sta/SSID={RETE.split()[0]}:IP=192.168.1.7] Hostname={OSPITE} $Sta/Password={CHIAVE.split(',')[0]}")
check("A6 schede che scrivono la rete con il nome (SSID=, IP=, Password=, Hostname=): come prima, più il nome "
      "dell'incisore in rete", "ReteDiProva" not in t and "192.168" not in t and OSPITE not in t and "Segr3ta" not in t, t)
t = s("[MSG:Mode=STA:SSID=Casa Mia:Status=Connected:IP=192.168.1.7:MAC=AA:BB:CC:DD:EE:FF]\n"
      "[MSG:INFO: Connecting to STA SSID:Rete Mia]\n[MSG:Connecting CasaMia]\n[MSG:Connected with Casa Mia]\n"
      "[MSG:Cannot connect to Rete]\n$Sta/Password=se gre:to\nMAC=AA-BB-CC-DD-EE-FF fine")
check("A6b nome con gli spazi, «SSID:», messaggi «Connecting nome», MAC con i due punti, password con «:»: non "
      "resta niente (prima restavano « Mia», cinque sesti del MAC e i nomi nei messaggi)",
      not any(x in t for x in ("Casa", "Mia", "Rete", "BB", "EE", "gre", ":to", "192")) and "Status=Connected" in t
      and "[MSG:Connecting ***]" in t and t.endswith(" fine"), t)
t = s("[MSG:No SSID]\n[MSG:Connecting...]\n< [MSG:Disabled]\nConnessa: True · porta COM3\n[MSG:Caution: Unlocked]")
check("A6c i messaggi che non portano un nome restano com'erano", t == "[MSG:No SSID]\n[MSG:Connecting...]\n"
      "< [MSG:Disabled]\nConnessa: True · porta COM3\n[MSG:Caution: Unlocked]", t)
check("A7 testo vuoto o senza impostazioni: invariato", s("") == "" and s(None) is None
      and s("G1 X53 Y54 S300 F3000") == "G1 X53 Y54 S300 F3000" and s("riga 53: 54 punti") == "riga 53: 54 punti")

print("--- B. il riassunto e lo zip veri")
w = main_window.MainWindow()
w._confirm_discard = lambda: True
grezze = {"0": "10", "32": "1", "50": "1", "51": "MKS_DLC", "52": "87654321", "53": RETE, "54": CHIAVE,
          "100": "80.000", "110": "36000.000", "130": "450.000", "131": "440.000", "300": OSPITE}
w.profile.raw_settings = dict(grezze)
comm = w.comm_log if hasattr(w, "comm_log") else diag.CommLog(w.ctl)
comm.settings = dict(grezze)
for k, v in grezze.items():
    comm.add("<", f"${k}={v}")
comm.add("<", f"[MSG:Sta/SSID={RETE.split()[0]}:IP=192.168.1.7]")
somm = diag.summary_text(win=w)
check("B1 riassunto del rapporto: nessun segreto; l'area di lavoro c'è ancora", not any(x in somm for x in SEGRETI)
      and "'130': '450.000'" in somm and "'53': '********'" in somm, [x for x in SEGRETI if x in somm])
cartella = os.path.join(diag.config_dir() if hasattr(diag, "config_dir") else _T, "")
zp = os.path.join(_T, "rapporto.zip")
diag.make_report(zp, win=w, comm=comm, extra={"copie-impostazioni-scheda.txt": "\n".join(f"${k}={v}" for k, v in grezze.items()),
                                              "diario.json": {"impostazioni": grezze}})
trovati, nomi, tutto = [], [], ""
with zipfile.ZipFile(zp) as z:
    for n in z.namelist():
        nomi.append(n)
        dati = z.read(n)
        try:
            testo = dati.decode("utf-8")
        except UnicodeDecodeError:
            continue
        tutto += testo
        trovati += [(n, x) for x in SEGRETI + ("ReteDiProva", "192.168.1.7") if x in testo]
check("B2 nello zip, in nessun file di testo, ci sono nome della rete, password, nome in rete o indirizzo",
      not trovati and len(nomi) >= 4, (trovati, nomi))
check("B3 …e le impostazioni che servono all'assistenza ci sono ancora ($130, $110, $32)", "$130=450.000" in tutto
      and "$110=36000.000" in tutto and "$32=1" in tutto and "$53=********" in tutto)
w.close()

print("--- C. profilo condiviso (.flcprofile)")
from freelasercut.profile import MachineProfile  # noqa: E402

pr = MachineProfile()
pr.raw_settings = dict(grezze)
prima = dict(pr.raw_settings)
fp = os.path.join(_T, "prova.flcprofile")
profile_share.export_profile(pr, fp)
testo = open(fp, encoding="utf-8").read()
scritte = json.loads(testo)["profile"].get("raw_settings", {})
check("C1 nel file esportato non ci sono nome della rete, password e nome in rete; le altre impostazioni sì",
      not any(x in testo for x in SEGRETI) and "MKS_DLC" not in testo and scritte.get("130") == "450.000"
      and not any(k in scritte for k in ("50", "51", "52", "53", "54", "300")), sorted(scritte))
check("C2 esportare non cambia il profilo in uso", pr.raw_settings == prima)
letto = profile_share.read_profile(fp)
lp = letto[0] if isinstance(letto, tuple) else letto
check("C3 il file si rilegge come prima (area e impostazioni numeriche)", lp is not None
      and getattr(lp, "raw_settings", {}).get("130") == "450.000")
vecchio = json.loads(testo)
vecchio["profile"]["raw_settings"].update({"52": "87654321", "53": "12345", "300": "7"})
fv = os.path.join(_T, "vecchio.flcprofile")
json.dump(vecchio, open(fv, "w", encoding="utf-8"))
lv = profile_share.read_profile(fv)
lv = lv[0] if isinstance(lv, tuple) else lv
check("C4 un file esportato da una versione di prima, con la rete dentro (anche fatta di sole cifre): importandolo "
      "quelle voci si scartano", lv is not None and not any(k in lv.raw_settings for k in ("52", "53", "300"))
      and lv.raw_settings.get("130") == "450.000", getattr(lv, "raw_settings", None))
check("C5 elenco delle impostazioni di rete: $50–$59, $70–$79, $300–$399, e non $5, $32, $130",
      all(n in profile_share.RETE for n in (50, 53, 54, 59, 70, 79, 300, 399))
      and not any(n in profile_share.RETE for n in (5, 32, 49, 60, 100, 130, 299, 400)))

print("--- D. guasto voluto")
veri = (diag._NET_RIGHE, diag._NET_VOCI)
import re  # noqa: E402

diag._NET_RIGHE = diag._NET_VOCI = re.compile(r"(?!x)x()()")
try:
    g = diag.sanitize(f"'53': '{RETE}'\n$54={CHIAVE}")
finally:
    diag._NET_RIGHE, diag._NET_VOCI = veri
check("D1 guasto voluto (regole spente): nome e password restano nel testo — le prove A e B lo vedono",
      RETE in g and CHIAVE in g)

print(f"\n{sum(results)}/{len(results)} superati")
esci(0 if all(results) else 1)
