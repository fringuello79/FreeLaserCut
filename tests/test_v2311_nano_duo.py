# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.11 (funzione in prova): Longer Nano Duo, incisore galvo con firmware GRBL (rapporto FDBB di
Valerio, 1/12/2026, e file NanoDuo.lbdev di Longer).
Casi: senza funzioni in prova tutto come nella 0.23.10 (elenco, riconoscimento, G-code); con le funzioni in prova la
voce c'è, si riconosce dalla scheda vera, il profilo ha 160 × 140, 921600 baud, niente homing, M98 all'inizio e M99
alla fine di ogni lavoro (una volta sola, prima di G90 e dopo l'ultimo M5); avviso se la macchina è sull'infrarosso;
nel rapporto i dati della rete scritti dalla scheda in $I non escono in chiaro. Guasti voluti: M98 dopo il primo
movimento, M99 mancante, mascheramento tolto.
"""
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QCoreApplication  # noqa: E402
from PySide6.QtGui import QTransform  # noqa: E402

app = QCoreApplication.instance() or QCoreApplication([])

from freelasercut import admin, diag, machines  # noqa: E402
from freelasercut.core import gcode  # noqa: E402
from freelasercut.core.document import Document, RectShape  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402
from freelasercut.settings_store import app_settings  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK  " if cond else "KO  ") + name + (f"  [{info}]" if info and not cond else ""))


NANO = "Longer Nano Duo (galvo)"
# $I e $$ veri del rapporto FDBB (le righe della rete sono inventate: quelle vere non si copiano)
INFO = ["[Build:Jan  7 2026 10:48:12]", "[OPT:ZPSW,248,1024]", "[Board:LGT Laser NanoDuo MAIN V1.2]",
        "[Machine:NanoDuo]", "[Software:V0.1.22]", "[Wavelength:450nm]", "[Power:20W]",
        "[Working Size:XSIZE=160.00:YSIZE=140.00]",
        "[MSG:Mode=STA:SSID=CasaMia:IP=192.168.1.77:MAC=30-ED-A0-00-00-01]",
        "[MSG:Mode=AP:SSDI=LongerLaser_0001:IP=192.168.0.1:MAC=30-ED-A0-00-00-02:password=12345678]"]
SET = {"0": "1", "1": "250", "10": "1", "11": "0.010", "12": "0.002", "13": "0", "20": "0", "21": "0", "22": "0",
       "30": "1000", "31": "0", "32": "1", "100": "40.000", "101": "40.000", "102": "100.000", "110": "300000.000",
       "111": "300000.000", "112": "1000.000", "120": "800000.000", "121": "800000.000", "122": "200.000",
       "130": "160.000", "131": "140.000", "132": "300.000"}


def job_for(profile):
    doc = Document()
    r = RectShape(20, 20)
    r.apply(QTransform.fromTranslate(70, 60))
    doc.add(r)
    # come la finestra principale: no_g55 dal profilo, offset G54 della scheda a zero
    job = gcode.generate(doc, profile, gcode.JobOptions(start_from="absolute", no_g55=bool(profile.no_g55),
                                                        g54_offset=(0.0, 0.0)))
    return [ln.split(";")[0].strip() for ln in job.lines]


def first_move(cmds):
    return next(i for i, c in enumerate(cmds) if c.startswith(("G0 ", "G1 ")))


# --- 1. senza funzioni in prova: come la 0.23.10
qs = app_settings()
admin.set_unlocked(qs, False)
qs.sync()
check("1 bloccato: la voce non è nell'elenco", NANO not in machines.catalog_names())
check("1 bloccato: l'elenco è quello di prima", machines.catalog_names() == machines.catalog_names(trial=False))
i0 = machines.identify(banner=["Grbl 1.1h ['$' for help]"], info=INFO, settings=SET, baud=921600)
check("1 bloccato: la scheda non diventa il Nano Duo", i0.model != NANO, i0.model)
c0 = job_for(MachineProfile())
check("1 profilo normale: niente M98 né M99", "M98" not in c0 and "M99" not in c0)

# --- 2. con le funzioni in prova
admin.set_unlocked(qs, True)
qs.sync()
check("2 sbloccato: la voce c'è, una volta sola", machines.catalog_names().count(NANO) == 1)
i1 = machines.identify(banner=["Grbl 1.1h ['$' for help]"], info=INFO, settings=SET, baud=921600)
check("2 riconosciuto dalla scheda vera", i1.model == NANO and i1.vendor == "Longer", (i1.model, i1.vendor))
check("2 nota della funzione in prova", any("galvo" in t for _lv, t in i1.notes), i1.notes)
check("2 sul laser blu nessun avviso dell'infrarosso", not any("1064" in t for _lv, t in i1.notes))
p = machines.build_profile(i1, SET, INFO)
check("2 profilo: 160 × 140, 921600 baud, niente homing, galvo",
      (p.bed_x, p.bed_y, p.baud, p.homing, p.galvo) == (160.0, 140.0, 921600, False, True),
      (p.bed_x, p.bed_y, p.baud, p.homing, p.galvo))
check("2 profilo: M98 + G4 P1 e M99 (come il G-code di LightBurn)", (p.job_start, p.job_end) == ("M98\nG4 P1", "M99"),
      (p.job_start, p.job_end))
check("2 profilo: 0 davanti a sinistra, assi non invertiti, solo G54 (foto e G-code di Valerio)",
      (p.origin_corner, p.invert_x, p.invert_y, p.tested_x, p.tested_y, p.no_g55) == ("fl", False, False, True, True, True),
      (p.origin_corner, p.invert_x, p.invert_y, p.no_g55))
check("2 profilo: 5000 mm/s dalla scheda", p.max_rate_x == 300000.0 and p.s_max == 1000.0, (p.max_rate_x, p.s_max))
check("2 profilo: niente aria (la macchina non ce l'ha)", p.air_cmds()[0] in ("", None), p.air_cmds())
pre = machines.preset_profile(NANO)
check("2 modello scelto a mano senza macchina: stessi valori",
      (pre.bed_x, pre.baud, pre.homing, pre.job_start, pre.job_end) == (160.0, 921600, False, "M98\nG4 P1", "M99"))

# --- 3. G-code
c = job_for(p)
check("3 M98 una volta, prima di G90 e di ogni movimento",
      c.count("M98") == 1 and c.index("M98") < c.index("G90 G21") < first_move(c), c[:8])
last_off = max(i for i, x in enumerate(c) if x.startswith("M5"))
check("3 G4 P1 subito dopo M98, prima di G90", c.index("G4 P1") == c.index("M98") + 1 < c.index("G90 G21"), c[:8])
check("3 niente G55 né G10 (come LightBurn: G54)", not any(x.startswith(("G55", "G10")) for x in c), c[:14])
check("3 i tratti accesi restano dentro il campo 160 × 140",
      all(0 <= float(t[1:]) <= 160 for x in c if x.startswith("G1") for t in x.split() if t[:1] == "X")
      and all(0 <= float(t[1:]) <= 140 for x in c if x.startswith("G1") for t in x.split() if t[:1] == "Y"))
check("3 M99 una volta, dopo l'ultimo M5", c.count("M99") == 1 and c.index("M99") > last_off, c[-6:])
check("3 M99 è l'ultimo comando", [x for x in c if x][-1] == "M99", c[-4:])
check("3 righe pulite: commenti e righe vuote non passano",
      gcode._job_lines("  M98 ; inizio\n\n;solo commento\r\n$nano/led=on\n") == ["M98", "$nano/led=on"])
# guasti voluti: le stesse prove devono accorgersene
bad = list(c)
bad.remove("M98")
bad.insert(first_move(bad) + 1, "M98")
check("3 guasto voluto visto: M98 dopo il primo movimento", not (bad.index("M98") < first_move(bad)))
bad2 = [x for x in c if x != "M99"]
check("3 guasto voluto visto: M99 mancante", bad2.count("M99") != 1)

# --- 4. infrarosso acceso
INFO_IR = [x.replace("450nm", "1064nm") for x in INFO]
i2 = machines.identify(banner=[], info=INFO_IR, settings=SET, baud=921600)
check("4 macchina sull'infrarosso: avviso", any(lv == "warn" and "1064" in t for lv, t in i2.notes), i2.notes)

# --- 5. rapporto: dati della rete nascosti
txt = diag.sanitize("\n".join(INFO))
check("5 nome della rete, indirizzi, MAC e password non escono",
      not any(s in txt for s in ("CasaMia", "192.168.1.77", "192.168.0.1", "30-ED-A0", "12345678", "LongerLaser_0001")),
      txt[-200:])
check("5 il resto di $I resta leggibile", "[Board:LGT Laser NanoDuo MAIN V1.2]" in txt and "SSID=***" in txt)
check("5 righe normali intatte", diag.sanitize("G1 X10 Y10 S500 F3000") == "G1 X10 Y10 S500 F3000")
old = diag._NET_FIELDS
_altri = (diag._NET_NOMI, diag._NET_MAC)  # 0.23.15: il mascheramento è in tre regole, il guasto le toglie tutte
diag._NET_NOMI = diag._NET_MAC = __import__("re").compile(r"((?!x)x)((?!x)x)?")
diag._NET_FIELDS = __import__("re").compile(r"((?!x)x)")  # guasto voluto: mascheramento tolto
check("5 guasto voluto visto: senza mascheramento la password esce", "12345678" in diag.sanitize("\n".join(INFO)))
diag._NET_FIELDS = old
diag._NET_NOMI, diag._NET_MAC = _altri

# --- 6. salva e riapri
path = os.path.join(tempfile.mkdtemp(), "nano.json")
import json  # noqa: E402

with open(path, "w", encoding="utf-8") as fh:
    json.dump(p.file_dict(), fh)
q = MachineProfile.load(path)
check("6 salva e riapri: galvo, M98, M99 restano", (q.galvo, q.job_start, q.job_end, q.origin_corner) == (True, "M98\nG4 P1", "M99", "fl"))

admin.set_unlocked(qs, False)
qs.sync()
print(f"\n{sum(results)}/{len(results)} controlli superati")
sys.exit(0 if all(results) else 1)
