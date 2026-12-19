# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Libreria materiali per il Longer B1 40W.

Valori di partenza dalle tabelle ufficiali Longer per il B1 40W (agosto 2023),
convertiti nel formato di FreeLaserCut: potenza in %, velocità in mm/min, passate,
sfocatura consigliata (spostamento del fuoco, si fa a mano: la lente è fissa).
Sono un punto di partenza: legno e lotti diversi cambiano. Con il "Test materiale"
si affinano e si salvano come voci proprie.
"""
import json
import os
from dataclasses import asdict, dataclass, field

from ..profile import config_dir


@dataclass
class Material:
    name: str
    operation: str  # incisione | taglio
    thickness: float = 0.0  # mm (0 = superficie)
    power: float = 30.0  # %
    speed: float = 1000.0  # mm/min
    passes: int = 1
    defocus: float = 0.0  # mm
    mode: str = "fill"  # fill | line | image
    interval: float = 0.1
    note: str = ""
    source: str = "Longer B1 40W"
    machine: str = "Longer B1 40W"

    def key(self):
        # 0.23.18 (Michele D., gruppo di Stefano Modena): anche la modalità. Prima «Incisione 3 mm» in riempimento
        # salvata sopra «Incisione 3 mm» a linea la sostituiva: sullo stesso materiale e spessore servono tutte e due
        return (self.name.lower(), self.operation, round(self.thickness, 2), self.mode)

    def label(self):
        from ..i18n import tr

        t = f" {self.thickness:g} mm" if self.thickness else ""
        op = {_E: tr("Incisione"), _C: tr("Taglio")}.get(self.operation, self.operation.capitalize())
        return f"{op}{t}"

    def mode_label(self):
        """0.23.18: la modalità scritta, per distinguere due voci con la stessa operazione e lo stesso spessore."""
        from ..i18n import tr

        return {"fill": tr("Riempimento"), "line": tr("Linea"), "image": tr("Immagine")}.get(self.mode, self.mode)

    def shown_name(self):
        return shown(self.name)

    def shown_note(self):
        return shown(self.note)

    def summary(self):
        from .. import units

        s = f"{self.power:g}% · {units.fmt(self.speed)} · {self.passes}×"
        if self.defocus:
            s += f" · sfocatura {self.defocus:g} mm"
        return s


_E, _C = "incisione", "taglio"


def shown(text):
    """0.23.5 (PeterZ): nome, nota o fonte di una voce delle tabelle nella lingua dell'interfaccia. I dati restano in
    italiano, come le chiavi: le voci salvate dall'utente, i progetti e i comandi da Claude non cambiano. Un testo che
    non è nei cataloghi (le voci scritte dall'utente) si mostra com'è."""
    if not text:
        return text
    from ..i18n import tr

    return tr(text)


def table_texts():
    """Tutti i testi delle tabelle che si mostrano tradotti (per le prove delle traduzioni)."""
    out = set()
    for m in builtin() + other_tables() + [x for model in _E1_TABLES for x in official(model)]:
        out.update(t for t in (m.name, m.note, m.source) if t)
    return out


# nome, operazione, spessore, potenza, velocità, passate, sfocatura, nota
_LONGER_B1_40W = [
    ("Bambù", _E, 0, 50, 10000, 1, 0, ""),
    ("Cartone", _E, 0, 40, 10000, 1, 0, ""),
    ("Legno duro", _E, 0, 40, 10000, 1, 0, ""),
    ("Gomma (per timbri)", _E, 0, 70, 5000, 1, 0, ""),
    ("Ceramica", _E, 0, 80, 4000, 1, 0, ""),
    ("Pino", _E, 0, 50, 10000, 1, 0, ""),
    ("Pelle / cuoio", _E, 0, 30, 10000, 1, 0, ""),
    ("Denim (jeans)", _E, 0, 30, 10000, 1, 0, ""),
    ("Carta kraft", _E, 0, 10, 6000, 1, 0, ""),
    ("Specchio", _E, 0, 60, 10000, 1, 0, "Sul retro verniciato"),
    ("Schiuma ad alta densità", _E, 0, 15, 10000, 1, 0, ""),
    ("Metallo verniciato a polvere (nero)", _E, 0, 100, 300, 1, 0, "Lento: rimuove la vernice"),
    ("Ciottolo / pietra", _E, 0, 60, 5000, 1, 0, ""),
    ("Tiglio (basswood)", _E, 0, 30, 10000, 1, 0, ""),
    ("Alluminio anodizzato colorato", _E, 0, 60, 6000, 1, 0, "Testato su viola/rosa"),
    ("Acciaio inox", _E, 0, 80, 10000, 1, 0, "Marcatura superficiale"),
    ("Vetro (verniciato blu)", _E, 0, 50, 3000, 1, 0, "Il vetro trasparente va verniciato: il blu 450 nm lo attraversa"),
    ("Acrilico nero", _E, 0, 30, 10000, 1, 0, ""),
    ("Acrilico traslucido (arancio)", _E, 0, 25, 2500, 1, 0, "Acrilico trasparente o bianco: non assorbe il blu"),
    ("Piastra rame per PCB", _E, 0, 90, 5000, 1, 0, ""),
    ("MDF", _E, 0, 35, 10000, 1, 0, ""),
    ("Cartone", _C, 3, 100, 6000, 1, 0, ""),
    ("Acrilico (nero/colorato)", _C, 3, 100, 500, 1, 0, ""),
    ("Acrilico (nero/colorato)", _C, 10, 100, 130, 2, 0, ""),
    ("Acrilico (nero/colorato)", _C, 15, 100, 100, 2, 10, ""),
    ("Acrilico (nero/colorato)", _C, 50, 100, 300, 22, 10, "Molte passate: controlla la temperatura"),
    ("Tessuto non tessuto (TNT)", _C, 0.18, 100, 6000, 1, 0, ""),
    ("Pino", _C, 15, 100, 150, 1, 2, ""),
    ("Pino", _C, 20, 100, 200, 1, 2, ""),
    ("Pino", _C, 30, 100, 100, 3, 10, ""),
    ("Pelle / cuoio", _C, 0.5, 100, 7000, 1, 0, ""),
    ("Paulonia", _C, 15, 100, 350, 1, 2.5, ""),
    ("Paulonia", _C, 20, 100, 300, 1, 2.5, ""),
    ("Paulonia", _C, 25, 100, 200, 1, 10, ""),
    ("Denim (jeans)", _C, 0.5, 100, 3500, 1, 0, ""),
    ("Carta kraft", _C, 0.1, 100, 18000, 1, 0, ""),
    ("Tiglio (basswood)", _C, 2, 100, 1800, 1, 0, ""),
    ("Tiglio (basswood)", _C, 3, 100, 1400, 1, 0, ""),
    ("Tiglio (basswood)", _C, 5, 100, 900, 1, 0, ""),
    ("Tiglio (basswood)", _C, 6, 100, 600, 1, 0, ""),
    ("Tiglio (basswood)", _C, 8, 100, 270, 1, 2.5, ""),
    ("Tiglio (basswood)", _C, 9.5, 100, 450, 1, 2.5, ""),
    ("Tiglio (basswood)", _C, 15, 100, 150, 1, 2.5, ""),
    ("Tiglio (basswood)", _C, 20, 100, 100, 1, 10, ""),
    ("Tiglio (basswood)", _C, 40, 100, 300, 20, 10, "Molte passate: sorveglia sempre"),
    ("Legno duro", _C, 11, 100, 250, 1, 2.5, ""),
    ("Acciaio inox (lamina)", _C, 0.05, 100, 3000, 1, 0, ""),
    ("Acciaio inox (lamina)", _C, 0.1, 100, 500, 1, 0, ""),
    ("Acciaio inox (lamina)", _C, 0.15, 100, 100, 1, 0, ""),
    ("MDF", _C, 5, 100, 700, 1, 2.5, ""),
    ("MDF", _C, 12, 100, 500, 5, 2.5, ""),
]


# 0.19.5: tabella ufficiale Sculpfun per la serie E1 («Sculpfun machines parameters», foglio «E1», Google Sheets
# linkato dal centro download sculpfun.com, letto il 14/11/2026). Per modello del catalogo (machines.E1): valori di
# partenza del produttore, non provati con FreeLaserCut. Accelerazione 1000 e intervallo 0,1 mm in tutte le righe;
# dove Sculpfun scrive «Stucki» (retinatura per le foto) qui resta il riempimento, con la nota.
_SC = "Tabella Sculpfun E1"
_ST = "Sculpfun: per le foto con retinatura Stucki"
_E1_ENGRAVE_12 = [
    ("Compensato di tiglio", 20, 6000, _ST), ("MDF", 20, 6000, _ST), ("Alluminio anodizzato nero", 40, 10000, _ST),
    ("Ardesia", 60, 10000, ""), ("Pelle / cuoio", 40, 10000, ""), ("Carta kraft", 10, 10000, ""),
    ("Cartone ondulato", 20, 10000, ""), ("Acrilico (nero/colorato)", 40, 10000, _ST),
    ("Carta fotografica nera", 10, 10000, _ST), ("Ferro (togliere la ruggine)", 80, 10000, _ST),
    ("Acciaio inox", 70, 10000, _ST),
]
_E1_CUT_12 = [("Compensato di tiglio", 3, 100, 600), ("Compensato di tiglio", 5, 100, 360),
              ("Compensato di tiglio", 8, 100, 160), ("MDF", 3, 100, 200), ("Paulonia", 10, 100, 180)]
_E1_ENGRAVE_21 = [
    ("Compensato di tiglio", 10, 5000, _ST), ("MDF", 10, 5500, _ST), ("Alluminio anodizzato nero", 10, 6000, _ST),
    ("Ardesia", 10, 6000, ""), ("Carta kraft", 6, 5000, ""), ("Cartone ondulato", 10, 6000, ""),
    ("Acrilico (nero/colorato)", 10, 6000, _ST),
]
_E1_CUT_21 = [("Compensato di tiglio", 3, 100, 750), ("Compensato di tiglio", 5, 100, 400),
              ("Compensato di tiglio", 8, 100, 200), ("Compensato di tiglio", 10, 100, 100), ("MDF", 3, 100, 300),
              ("Paulonia", 10, 100, 300)]
_E1_ENGRAVE_IR = [
    ("Acciaio inox", 100, 1000, _ST), ("Carta fotografica nera", 15, 4000, _ST), ("Piastra rame per PCB", 100, 1000, ""),
    ("Ciottolo / pietra", 80, 3000, _ST), ("Acrilico nero", 35, 4000, _ST), ("Alluminio (argento)", 100, 1000, ""),
    ("Alluminio anodizzato nero", 20, 10000, _ST),
]
# 0.21.2: tabella Sculpfun «iCube Ultra Engraving Parameter» (PDF di Sculpfun pubblicato dal rivenditore LaserBuying,
# laserbuying.com; sul sito Sculpfun non c'è, letta il 21/11/2026). Accelerazione 500, interlinea 0,05 mm e retinatura
# Stucki in tutte le righe; velocità in mm/min. Il diodo da 12 W è lo stesso della iCube Ultra normale e della Dual.
_SCI = "Tabella Sculpfun iCube Ultra"
_ICU_ENGRAVE_12 = [
    ("Compensato di tiglio", 70, 10000, _ST), ("MDF", 40, 10000, _ST), ("Alluminio anodizzato nero", 15, 10000, _ST),
    ("Ciottolo / pietra", 50, 10000, _ST), ("Pelle / cuoio", 60, 10000, _ST), ("Carta kraft", 30, 10000, _ST),
    ("Cartone ondulato", 30, 10000, _ST), ("Acrilico (nero/colorato)", 100, 8000, _ST),
    ("Carta fotografica nera", 25, 10000, _ST), ("Ferro (togliere la ruggine)", 100, 1000, _ST),
    ("Acciaio inox", 100, 9000, _ST),
]
_ICU_CUT_12 = [("Compensato di tiglio", 3, 100, 420), ("Compensato di tiglio", 5, 100, 250), ("Paulonia", 10, 100, 180)]
_ICU_ENGRAVE_IR = [
    ("Acciaio inox", 100, 5000, _ST), ("Ferro (togliere la ruggine)", 100, 5000, _ST),
    ("Alluminio anodizzato nero", 100, 7000, _ST), ("Ciottolo / pietra", 100, 2000, _ST), ("Pelle / cuoio", 100, 1000, _ST),
    ("Ottone", 100, 1000, _ST), ("Carta fotografica nera", 50, 10000, _ST),
]
# modello del catalogo: (incisioni, tagli, interlinea in mm, fonte)
_E1_TABLES = {"Sculpfun E1 12W": (_E1_ENGRAVE_12, _E1_CUT_12, 0.1, _SC),
              "Sculpfun E1 Pro 21W": (_E1_ENGRAVE_21, _E1_CUT_21, 0.1, _SC),
              "Sculpfun E1 3W IR": (_E1_ENGRAVE_IR, [], 0.1, _SC),
              "Sculpfun iCube Ultra 12W": (_ICU_ENGRAVE_12, _ICU_CUT_12, 0.05, _SCI),
              "Sculpfun iCube Ultra Dual 12W": (_ICU_ENGRAVE_12, _ICU_CUT_12, 0.05, _SCI),
              "Sculpfun iCube Ultra Dual 1.2W IR": (_ICU_ENGRAVE_IR, [], 0.05, _SCI)}


def official(model):
    """Voci ufficiali del produttore per questo modello del catalogo (serie E1, iCube Ultra), o [] se non ce ne sono."""
    t = _E1_TABLES.get(model or "")
    if t is None:
        return []
    engrave, cut, step, src = t
    out = []
    for name, pw, sp, note in engrave:
        out.append(Material(name, _E, 0, float(pw), float(sp), 1, 0.0, "fill", step, note, src, model))
    for name, th, pw, sp in cut:
        out.append(Material(name, _C, float(th), float(pw), float(sp), 1, 0.0, "line", step, "", src, model))
    return out


def builtin():
    out = []
    for name, op, th, pw, sp, ps, df, note in _LONGER_B1_40W:
        out.append(Material(name, op, th, pw, sp, ps, df, "fill" if op == _E else "line", 0.1, note))
    return out


# 0.23.12 (Ale, 3/12): compensato di betulla, solo i tagli. Tabella ufficiale AlgoLaser «Check Material Settings By
# Machine» (algolaser.com/pages/material, letta il 3/12 e riletta il 5/12/2026): «Birch Plywood», potenza 100 %.
# Le righe da 4 a 12 mm sono quelle delle macchine da 22 W (Alpha 22W e Delta 22W, identiche), quelle da 15 e 20 mm
# delle macchine da 40 W (Delta 40W e Alpha MK2 40W, identiche). Ogni riga porta i watt della tabella da cui viene:
# other_tables() la adatta con la regola di scaled() usando watt dell'utente / watt della riga, non i 48 W del B1.
# L'incisione della betulla non c'è: le righe AlgoLaser sono in scala di grigi al 100 % e non coerenti fra loro
# (stessi 22 W: 10000 e 25000 mm/min). L'ulivo non c'è: nessun produttore pubblica valori (cercato il 3/12/2026).
_AL = "AlgoLaser"  # fonte delle righe (si mostra come «Tabella AlgoLaser», come «Tabella Longer B1 40W»)
REFERENCE_WATTS = 48.0  # potenza ottica del B1 40W della tabella di base: «ratio» è watt dell'utente / questi
# nome, spessore, potenza %, velocità, passate, watt della tabella
_BIRCH_CUT = [("Compensato di betulla", 4, 100, 400, 1, 22), ("Compensato di betulla", 6, 100, 300, 1, 22),
              ("Compensato di betulla", 9, 100, 100, 1, 22), ("Compensato di betulla", 12, 100, 100, 3, 22),
              ("Compensato di betulla", 15, 100, 200, 1, 40), ("Compensato di betulla", 20, 100, 200, 4, 40)]


def other_tables(ratio=None, reference=False):
    """Voci prese dalle tabelle di altri produttori, ognuna con la sua fonte e i suoi watt (0.23.12: la betulla).
    ratio come in library(); reference: la macchina attiva è il B1 40W della tabella di base (lì ratio è None perché
    il profilo scrive una forbice, «44–48 W», ma la potenza si sa: vale REFERENCE_WATTS).
    Con la potenza non nota restano i valori della tabella d'origine, che sono prudenti (potenze più basse del B1);
    altrimenti si adattano alla potenza dell'utente."""
    if not ratio and reference:
        ratio = 1.0
    out = []
    for name, th, pw, sp, ps, watts in _BIRCH_CUT:
        m = Material(name, _C, float(th), float(pw), float(sp), ps, 0.0, "line", 0.1, "", _AL, f"AlgoLaser {watts:g} W")
        out.append(scaled(m, ratio * REFERENCE_WATTS / watts) if ratio and ratio > 0 else m)
    return out


def user_path():
    return os.path.join(config_dir(), "materials.json")


def load_user():
    try:
        with open(user_path(), encoding="utf-8") as fh:
            data = json.load(fh)
        return [Material(**{k: v for k, v in d.items() if k in Material.__dataclass_fields__}) for d in data]
    except (OSError, ValueError, TypeError):
        return []


def save_user(items):
    # 0.23.7: prima il testo, poi il file, e il file senza mai restare a metà (safe_write): un errore qui azzerava la
    # libreria dei materiali salvati, che al prossimo avvio risultava vuota senza dire niente
    from .. import safe_write

    text = json.dumps([asdict(m) for m in items], indent=1, ensure_ascii=False)
    safe_write.write_text(user_path(), text)


MIN_SPEED = 100.0  # mm/min: sotto, invece di rallentare ancora, la stima aggiunge passate


def scaled(m: Material, ratio):
    """Stima di partenza per un laser di potenza diversa dal B1 40W della tabella (0.19.2).

    ratio = potenza ottica del laser dell'utente / potenza ottica del B1 40W. L'idea è tenere uguale l'energia per
    millimetro: si alza la potenza in percentuale; arrivati al 100% si rallenta; sotto MIN_SPEED si aggiungono
    passate. È una stima (fuoco, punto e materiale contano quanto la potenza): va verificata con il test materiale.
    Con ratio assente o vicino a 1 la voce resta com'è."""
    if not ratio or ratio <= 0 or abs(ratio - 1.0) < 0.03:
        return m
    from dataclasses import replace

    pct = m.power / ratio
    speed, passes = float(m.speed), int(m.passes)
    if pct > 100.0:
        speed *= 100.0 / pct
        pct = 100.0
        if speed < MIN_SPEED:
            passes = max(passes, int(-(-passes * MIN_SPEED // speed)))
            speed = MIN_SPEED
    return replace(m, power=float(max(1, round(pct))), speed=_round2(speed), passes=passes)


def _round2(v):
    """Due cifre significative: una stima non ha senso scritta al millimetro al minuto."""
    if v <= 0:
        return v
    import math

    k = 10 ** (int(math.floor(math.log10(v))) - 1)
    return float(round(v / k) * k)


def library(ratio=None, model=None, reference=False):
    """Voci dell'utente (prima, hanno la precedenza) + tabella Longer.
    ratio: vedi scaled(); vale solo per le voci della tabella, quelle dell'utente restano come le ha salvate.
    model (0.19.5): se il produttore ha una tabella sua per quel modello (official), si usa quella al posto della
    stima dalla tabella Longer.
    reference (0.23.12): la macchina attiva è il B1 40W della tabella di base (vedi other_tables)."""
    user = load_user()
    keys = {m.key() for m in user}
    own = official(model)
    if own:
        return user + [m for m in own if m.key() not in keys]
    base = [scaled(m, ratio) for m in builtin()] + other_tables(ratio, reference)
    return user + [m for m in base if m.key() not in keys]


def apply_to_layer(m: Material, cs):
    cs.mode = m.mode if cs.mode != "image" or m.mode == "image" else "image"
    cs.speed = m.speed
    cs.power_max = m.power
    cs.passes = m.passes
    cs.air = True
    if cs.mode in ("fill", "offset_fill"):
        cs.interval = m.interval
    cs.burn_curve = ""  # un altro materiale: la curva imparata del precedente non vale più
    # 0.23.18: il livello ricorda quale materiale gli è stato applicato (costi, valori per macchina)
    cs.material = {"nome": m.name, "operazione": m.operation, "spessore": round(float(m.thickness or 0.0), 2)}
    if not cs.name:
        cs.name = f"{shown(m.name)} · {m.label()}"


# ===================================================================== 0.23.18: esporta e importa la libreria
# Richiesta di un utente: ritrovare le proprie voci dopo una formattazione del PC. Progetto approvato da Ale il
# 15/12/2026 (documento di progetto). Il formato di materials.json NON cambia: questo è un file di
# scambio a parte, con tipo e versione, che contiene solo le voci dell'utente (mai le tabelle dei produttori) e, se
# chiesto, i materiali imparati (curve). Niente va alla macchina; nessun nome di file finisce nei rapporti.
LIB_EXT = ".flcmateriali"
LIB_TYPE = "freelasercut-materiali"
LIB_VERSION = 1
MAX_LIB_FILE = 4 * 1024 * 1024  # byte: una libreria vera sta in poche decine di kB
MAX_USER = 2000  # voci dell'utente al massimo
MAX_NAME = 80
MAX_NOTE = 400
# gli stessi limiti dei campi della finestra «Libreria materiali» (dialogs_materials.py)
LIMITS = {"thickness": (0.0, 100.0), "power": (0.0, 100.0), "speed": (1.0, 36000.0), "passes": (1, 100),
          "interval": (0.01, 2.0), "defocus": (0.0, 30.0)}
OPERATIONS = (_E, _C)
MODES = ("fill", "line", "image")
_TEXT = ("name", "operation", "mode", "note", "source", "machine")


def _campo(k):
    """Il nome di un campo come lo si legge nella finestra (non il nome interno)."""
    from ..i18n import tr

    return {"thickness": tr("Spessore"), "power": tr("Potenza"), "speed": tr("Velocità"), "passes": tr("Passate"),
            "interval": tr("Interlinea"), "defocus": tr("Sfocatura"), "operation": tr("Operazione"),
            "mode": tr("Modalità"), "note": tr("Note"), "source": tr("Fonte"), "machine": tr("Macchina")}.get(k, k)


def check_entry(d):
    """Una voce letta da un file -> (Material, "") se valida, (None, motivo) se no. Si prendono solo i campi
    conosciuti (un file di un'altra versione di FLC si legge lo stesso); numeri finiti e dentro i limiti della
    finestra; nome obbligatorio. Niente viene corretto in silenzio: una voce fuori dai limiti si scarta."""
    import math

    from ..i18n import tr

    if not isinstance(d, dict):
        return None, tr("non è una voce")
    name = d.get("name")
    if not isinstance(name, str) or not name.strip():
        return None, tr("manca il nome")
    if len(name.strip()) > MAX_NAME:
        return None, tr("nome troppo lungo")
    vals = {"name": name.strip()}
    if "operation" not in d:
        return None, tr("manca l'operazione")
    for k in ("operation", "mode", "note", "source", "machine"):
        v = d.get(k, Material.__dataclass_fields__[k].default)
        if not isinstance(v, str):
            return None, tr("campo «{0}» non è un testo", _campo(k))
        vals[k] = v.strip()
    if vals["operation"] not in OPERATIONS:
        return None, tr("operazione sconosciuta")
    if vals["mode"] not in MODES:
        return None, tr("modalità sconosciuta")
    if len(vals["note"]) > MAX_NOTE:
        return None, tr("nota troppo lunga")
    vals["source"] = vals["source"][:MAX_NAME] or "Personale"
    vals["machine"] = vals["machine"][:MAX_NAME]
    for k, (lo, hi) in LIMITS.items():
        v = d.get(k, Material.__dataclass_fields__[k].default)
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return None, tr("campo «{0}» non è un numero", _campo(k))
        v = float(v)
        if not math.isfinite(v) or v < lo or v > hi:
            return None, tr("campo «{0}» fuori dai limiti ({1:g}–{2:g})", _campo(k), lo, hi)
        if k == "passes":
            if v != int(v):
                return None, tr("campo «{0}» non è un numero intero", _campo(k))
            v = int(v)
        vals[k] = v
    return Material(**vals), ""


def export_library_text(items, curves=None):
    """Le voci dell'utente (ed eventualmente le curve dei materiali imparati) in un file JSON leggibile a mano."""
    from .. import __version__

    data = {"type": LIB_TYPE, "version": LIB_VERSION, "program": f"FreeLaserCut {__version__}",
            "materials": [asdict(m) for m in items[:MAX_USER]]}
    if curves:
        data["curves"] = [c.to_dict() for c in curves]
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"


def read_library(raw, existing):
    """Contenuto di un file di libreria (byte o testo) e voci già presenti ->
    {"error": testo o None, "entries": [Material valide, senza doppioni nel file], "discarded": [(nome, motivo)],
     "duplicates": [chiavi già presenti], "curves": [curve valide], "over": quante oltre MAX_USER}.
    Non salva niente. Un file rovinato, troncato, di un altro tipo o troppo grande dà solo l'errore: la libreria
    resta com'è."""
    from ..i18n import tr

    out = {"error": None, "entries": [], "discarded": [], "duplicates": [], "curves": [], "over": 0}
    bad = tr("Il file è rovinato o non è una libreria di materiali di FreeLaserCut.")
    if isinstance(raw, (bytes, bytearray)):
        if len(raw) > MAX_LIB_FILE:
            out["error"] = tr("Il file è troppo grande per essere una libreria di materiali (al massimo {0} MB).",
                              MAX_LIB_FILE // (1024 * 1024))
            return out
        try:
            raw = bytes(raw).decode("utf-8-sig")
        except UnicodeDecodeError:
            out["error"] = bad
            return out
    text = str(raw or "")
    if len(text.encode("utf-8")) > MAX_LIB_FILE:
        out["error"] = tr("Il file è troppo grande per essere una libreria di materiali (al massimo {0} MB).",
                          MAX_LIB_FILE // (1024 * 1024))
        return out
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        out["error"] = bad
        return out
    if not isinstance(data, dict) or data.get("type") != LIB_TYPE or not isinstance(data.get("materials"), list):
        out["error"] = bad
        return out
    v = data.get("version")
    if isinstance(v, bool) or not isinstance(v, int) or v < 1:
        out["error"] = bad
        return out
    if v > LIB_VERSION:
        out["error"] = tr("La libreria è stata fatta con una versione più nuova di FreeLaserCut: aggiorna il programma "
                          "e riprova.")
        return out
    mine = {m.key() for m in existing}
    seen = set()
    for d in data["materials"]:
        m, why = check_entry(d)
        if m is None:
            label = d.get("name") if isinstance(d, dict) and isinstance(d.get("name"), str) else "?"
            out["discarded"].append((str(label)[:MAX_NAME] or "?", why))
            continue
        if m.key() in seen:
            out["discarded"].append((m.name, tr("doppione nel file")))
            continue
        seen.add(m.key())
        out["entries"].append(m)
        if m.key() in mine:
            out["duplicates"].append(m.key())
    if len(out["entries"]) > MAX_USER:
        out["over"] = len(out["entries"]) - MAX_USER
        out["entries"] = out["entries"][:MAX_USER]
        out["duplicates"] = [k for k in out["duplicates"] if k in {m.key() for m in out["entries"]}]
    curves = data.get("curves", [])
    if isinstance(curves, list) and curves:
        from . import burn_curve

        for c in curves:
            try:
                bc = burn_curve.BurnCurve.from_dict(c)
            except (TypeError, ValueError, KeyError, IndexError, AttributeError):
                continue
            if bc.ok:
                out["curves"].append(bc)
    return out


def merge_library(existing, incoming, mode="add", keep="mine"):
    """La libreria che risulta: mode "add" (alle voci di prima si aggiungono quelle del file; per i doppioni
    keep="mine" tiene le proprie, "theirs" quelle del file) oppure "replace" (solo quelle del file). Mai oltre MAX_USER:
    nel dubbio restano le voci di prima. L'ordine: prima le voci nuove del file, poi le altre."""
    if mode == "replace":
        return list(incoming[:MAX_USER])
    inc = {m.key(): m for m in incoming}
    if keep == "theirs":
        rest = [m for m in existing if m.key() not in inc]
        out = list(incoming) + rest
    else:
        have = {m.key() for m in existing}
        out = [m for m in incoming if m.key() not in have] + list(existing)
    if len(out) > MAX_USER:
        out = out[len(out) - MAX_USER:] if keep != "theirs" else out[:MAX_USER]
    return out


def backup_user():
    """Copia della libreria attuale prima di un'importazione -> percorso della copia, o "" se non c'è niente da
    copiare. Nella stessa cartella, con data e ora nel nome: non sovrascrive mai una copia di prima."""
    import shutil
    import time

    src = user_path()
    if not os.path.exists(src):
        return ""
    base = os.path.join(os.path.dirname(src), "materials.prima-" + time.strftime("%Y%m%d-%H%M%S"))
    dest, n = base + ".json", 2
    while os.path.exists(dest):
        dest, n = f"{base}-{n}.json", n + 1
    shutil.copy2(src, dest)
    return dest


def restore_backup(path):
    """Rimette la libreria dalla copia fatta prima dell'importazione (o vuota se prima non c'era). -> True se riuscito."""
    from .. import safe_write

    try:
        if not path:
            safe_write.write_text(user_path(), "[]")
            return True
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        json.loads(text)
        safe_write.write_text(user_path(), text)
        return True
    except (OSError, ValueError):
        return False
