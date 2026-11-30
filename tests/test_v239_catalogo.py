# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.9: due laser chiesti dagli utenti con «Chiedi di aggiungere il tuo laser» (29/11/2026).

- OMTech K40+ 40W CO2 (LASER-ECAD): scheda GRBL «omtech» che rifiuta G55 (come nei rapporti 0A9C e 104A);
  pagina ufficiale OMTech: 200 × 300 mm, 300 mm/s.
- SWIITOL E18 PRO 18W (LASER-9085): nessuna pagina ufficiale trovata, valori dalla scheda vera della richiesta.

Casi: voci sceglibili e senza doppioni; area, velocità, accelerazione, G55; fonte solo dove c'è una pagina ufficiale;
nota e sue traduzioni (con i nomi veri dei comandi in ogni lingua); le schede vere delle due richieste propongono il
modello giusto; un guasto messo apposta (G55 dimenticato) viene visto.
"""
import json
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from freelasercut import machines  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK  " if cond else "KO  ") + name + (f"  [{info}]" if info and not cond else ""))


K40P = "OMTech K40+ 40W CO2"
SW = "SWIITOL E18 PRO 18W"
names = machines.catalog_names()
check("le due voci si scelgono dall'elenco, una volta sola", names.count(K40P) == 1 and names.count(SW) == 1)
check("nessun nome doppio nel catalogo", len({c[0] for c in machines.CATALOG}) == len(machines.CATALOG))

p = machines.preset_profile(K40P)
check("K40+: 300 × 200, 18.000 mm/min, 40 W CO2, accelerazione 1500",
      (p.bed_x, p.bed_y, p.max_rate_x, p.max_rate_y, p.optical_power, p.accel_x)
      == (300.0, 200.0, 18000.0, 18000.0, "40 W (CO2)", 1500.0), (p.bed_x, p.bed_y, p.max_rate_x, p.accel_x))
check("K40+: senza G55 fin dalla scelta del modello, porta 115200, aria M8", p.no_g55 and p.baud == 115200
      and p.air_on == "M8")
check("K40+: fonte = pagina ufficiale OMTech", machines.SOURCES.get(K40P, "").startswith("https://omtech.com/"))
q = machines.preset_profile(SW)
check("E18 PRO: 365 × 305, 20.000 mm/min (il più basso dei due assi), accelerazione 1000, G55 sì",
      (q.bed_x, q.bed_y, q.max_rate_x, q.accel_x, q.no_g55) == (365.0, 305.0, 20000.0, 1000.0, False))
check("E18 PRO: niente fonte (nessuna pagina ufficiale trovata)", SW not in machines.SOURCES)

n1, n2 = machines.NOTES.get(K40P, ""), machines.NOTES.get(SW, "")
check("nota K40+: GRBL, «Collega», non la M2 Nano, G55, Puntino spento, manopola",
      all(k in n1 for k in ("GRBL", "«Collega»", "«Collega una K40 (scheda M2 Nano)»", "G55", "Puntino",
                            "manopola")), n1)
check("nota E18 PRO: area, velocità dei due assi, «Leggi dalla macchina»",
      all(k in n2 for k in ("365 × 305", "35.000", "20.000", "«Leggi dalla macchina»")), n2)
NOMI = {"en": ("Connect", "Connect a K40 (M2 Nano board)", "Pointer", "Read from machine"),
        "es": ("Conectar", "Conectar una K40 (placa M2 Nano)", "Puntero", "Leer de la máquina"),
        "fr": ("Relier", "Connecter une K40 (carte M2 Nano)", "Pointeur", "Lire depuis la machine"),
        "pt": ("Ligar", "Conectar uma K40 (placa M2 Nano)", "Ponteiro", "Ler da máquina"),
        "de": ("Verbinden", "K40 verbinden (M2 Nano Board)", "Laserpunkt", "Von Maschine lesen")}
for lang, (conn, k40, punto, leggi) in NOMI.items():
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lang + ".json"), encoding="utf-8"))
    t1, t2 = cat.get(n1, ""), cat.get(n2, "")
    check(f"[{lang}] note tradotte, con i nomi dei comandi come nel programma",
          t1 and t2 and t1 != n1 and t2 != n2 and conn in t1 and k40 in t1 and punto in t1 and leggi in t2
          and cat.get("Collega") == conn and cat.get("Puntino") == punto and cat.get("Leggi dalla macchina") == leggi,
          (t1[:80], t2[:80]))


def scheda(ver, opt, s):
    st = dict(x.split("=") for x in s.split())
    return machines.identify(banner=["Grbl 1.1h ['$' for help]"], info=[ver, opt], settings={k[1:]: v for k, v in st.items()})


i = scheda("[VER:1.1h.24-01-15:]", "[OPT:VZHL,35,254]", "$110=18000.000 $111=18000.000 $130=300.000 $131=200.000")
check("la scheda vera della richiesta ECAD propone la K40+", i.model == K40P, (i.vendor, i.model, i.candidates))
i = scheda("[VER:V1.055.Oct 13 2023:]", "[OPT:HLSW,512,2048]", "$110=35000.000 $111=20000.000 $130=365.000 $131=305.000")
check("la scheda vera della richiesta 9085 propone la E18 PRO", i.model == SW, (i.vendor, i.model, i.candidates))
i = machines.identify(banner=["Grbl 1.1h ['$' for help] OMTECH"], info=[], settings={"130": "300", "131": "200"})
check("una scheda che scrive «OMTECH» viene da OMTech", i.vendor == "OMTech" and i.model == K40P, (i.vendor, i.model))

# guasto messo apposta: senza la voce in NO_G55 la K40+ partirebbe con G55
machines.NO_G55.discard(K40P)
check("guasto: tolta da NO_G55, il profilo non lo sa più (la prova sopra lo vedrebbe)",
      not machines.preset_profile(K40P).no_g55)
machines.NO_G55.add(K40P)

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
sys.exit(0 if ok == len(results) else 1)
