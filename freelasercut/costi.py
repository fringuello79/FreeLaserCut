# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Costi e preventivo di un lavoro (0.23.16, richiesta di universalecinema-boop, issue #38).

MODELLO DEL DATO
Importi: nella valuta scelta (solo un simbolo: il programma non converte valute), due decimali sullo schermo.
Tempi: secondi. Superfici: m². Potenze: W. Percentuali: 0–100 (ricarico fino a 1000).

Tre gruppi di dati, ognuno con la sua casa:
  MACCHINA   costo orario, watt alla presa, prezzo e ore di vita della sorgente laser. Per macchina (stessa chiave
             delle ore di lavoro, contaore.chiave). NON nel profilo della macchina: il profilo finisce nei rapporti
             per l'assistenza e nei profili esportati, e i costi di una persona sono affari suoi (riesame E.1).
  GENERALI   prezzo del kWh, tariffa oraria del lavoro a mano, ricarico, IVA, arrotondamento, simbolo della valuta.
  MATERIALI  prezzo ricordato per nome del materiale (al m² o al foglio).
Questi tre stanno in `costi.json` nella cartella dei dati del programma, accanto a `contaore.json`. Niente esce dal
computer: né rapporti, né profili esportati, né Galleria.
  PREVENTIVO quantità, pezzi per lavoro, materiale, superficie, sfrido, tempi a mano, extra, sconto: sono del lavoro,
             quindi del progetto (chiave `preventivo` del project.json, letta e scritta da document.py). Viaggia con
             il file del progetto: la finestra lo dice. Non va in Galleria.

CALCOLO (per un lavoro = il disegno una volta; n = lavori per fare la quantità)
  n = ceil(quantità / pezzi per lavoro)
  macchina  = costo orario × (tempo + pause di raffreddamento) × n
  energia   = watt alla presa × tempo × prezzo del kWh × n        (stima per eccesso: a vuoto si consuma meno)
  sorgente  = prezzo ÷ ore di vita × tempo a laser acceso × n     (0 se le ore di vita sono 0)
  materiale = al m²: prezzo × superficie × (1 + sfrido) × n;  al foglio: prezzo × n
  lavoro    = tariffa × (preparazione + rifinitura × quantità)
  extra     = extra per pezzo × quantità
  costo = somma; prezzo per pezzo = costo ÷ quantità × (1 + ricarico) × (1 − sconto), arrotondato PER ECCESSO al
  passo scelto (al centesimo se nessuno); totale dell'ordine = prezzo per pezzo × quantità (riesame E.3: i due numeri
  tornano sempre); IVA sul netto; guadagno = netto − costo (può essere negativo).
Ingressi rovinati (vuoti, testo, NaN, infiniti, fuori dai limiti): riportati nei limiti, mai un errore.
Nessuna dipendenza da Qt.
"""
import json
import math
import os
import time

FILE = "costi.json"
VERSIONE = 1
SCALA = (1, 5, 10, 25, 50)  # quantità della tabella dei prezzi (decisione di Ale, 11/12/2026)
PASSI = (0.0, 0.10, 0.50, 1.0)  # arrotondamento del prezzo per pezzo (0 = al centesimo)

# nome: (minimo, massimo, di serie)
MACCHINA = {
    "costo_orario": (0.0, 1000.0, 0.0),  # valuta all'ora di macchina occupata (ammortamento, affitto)
    "watt_presa": (0.0, 20000.0, 0.0),  # W assorbiti dalla presa con aria, aspiratore, refrigeratore accesi
    "sorgente_prezzo": (0.0, 100000.0, 0.0),  # prezzo del tubo o del modulo laser
    "sorgente_ore": (0.0, 100000.0, 0.0),  # ore di vita dichiarate della sorgente
}
GENERALI = {
    "prezzo_kwh": (0.0, 10.0, 0.0),
    "tariffa_h": (0.0, 1000.0, 0.0),
    "ricarico": (0.0, 1000.0, 0.0),
    "iva": (0.0, 100.0, 0.0),
    "arrotonda": (0.0, 1.0, 0.0),  # uno dei PASSI
}
PREVENTIVO = {
    "quantita": (1, 100000, 1),
    "pezzi_lavoro": (1, 10000, 1),
    "prezzo_materiale": (0.0, 100000.0, 0.0),
    "margine_mm": (0.0, 500.0, 5.0),  # superficie di serie: rettangolo del lavoro + 5 mm per lato (Ale, 11/12)
    "area_m2": (0.0, 100.0, 0.0),  # superficie scritta a mano
    "sfrido": (0.0, 500.0, 0.0),
    "preparazione_min": (0.0, 100000.0, 0.0),  # una volta per l'ordine
    "rifinitura_min": (0.0, 10000.0, 0.0),  # per pezzo
    "extra": (0.0, 100000.0, 0.0),  # per pezzo
    "sconto": (0.0, 100.0, 0.0),
}
UNITA = ("m2", "foglio")
SUPERFICI = ("lavoro", "mano")
VALUTA_DEF = "€"
MAX_MATERIALI = 300
MAX_NOME = 80


def _num(v, lo, hi, default, intero=False):
    if isinstance(v, bool):
        return default
    try:
        x = float(v)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(x):
        return default
    x = min(max(x, lo), hi)
    return int(round(x)) if intero else x


def _pulisci(d, limiti):
    d = d if isinstance(d, dict) else {}
    return {k: _num(d.get(k), lo, hi, df, intero=isinstance(df, int) and not isinstance(df, bool))
            for k, (lo, hi, df) in limiti.items()}


def _testo(v, n=MAX_NOME):
    return " ".join(str(v).split())[:n] if isinstance(v, str) else ""


def _flag(d, key, default):
    v = d.get(key) if isinstance(d, dict) else None
    return v if isinstance(v, bool) else default


def pulisci_macchina(d):
    out = _pulisci(d, MACCHINA)
    # 0.23.17: watt alla presa stimati dal programma (sì finché non li scrivi tu). Prima della 0.23.17 il campo non
    # c'era: chi aveva scritto dei watt li tiene (manuali), chi aveva 0 riceve la stima
    out["watt_auto"] = _flag(d, "watt_auto", out["watt_presa"] == 0)
    return out


def pulisci_generali(d):
    out = _pulisci(d, GENERALI)
    out["arrotonda"] = min(PASSI, key=lambda p: abs(p - out["arrotonda"]))
    v = _testo((d or {}).get("valuta") if isinstance(d, dict) else None, 6)
    out["valuta"] = v or VALUTA_DEF
    return out


def pulisci_preventivo(d):
    """Il preventivo di un progetto (anche letto da un file di chissà chi) -> dict pulito e nei limiti."""
    out = _pulisci(d, PREVENTIVO)
    d = d if isinstance(d, dict) else {}
    out["materiale"] = _testo(d.get("materiale"))
    out["unita"] = d.get("unita") if d.get("unita") in UNITA else "m2"
    out["superficie"] = d.get("superficie") if d.get("superficie") in SUPERFICI else "lavoro"
    # 0.23.17: pezzi in un lavoro contati dal disegno. Preventivi della 0.23.16: 1 = automatico, altro = scritto a mano
    out["pezzi_auto"] = _flag(d, "pezzi_auto", out["pezzi_lavoro"] == 1)
    return out


def materiale_dai_livelli(layers):
    """0.23.18 (proposta dei costi 2.3): il materiale da proporre nel preventivo, preso dai livelli che lavorano
    (uscita accesa). Contano prima i livelli di taglio (Linea): sono quelli che fanno i pezzi; se nessuno di loro sa il
    materiale, tutti. Più materiali diversi: nessuna proposta (non si indovina). -> «Pioppo 3 mm» oppure ""."""
    usati = [cs for cs in layers if getattr(cs, "output", True) is not False and hasattr(cs, "material_label")]
    for gruppo in ([cs for cs in usati if cs.mode == "line"], usati):
        nomi = {cs.material_label() for cs in gruppo} - {""}
        if len(nomi) == 1:
            return nomi.pop()
        if len(nomi) > 1:
            return ""
    return ""


def preventivo_vuoto(d):
    """True se il preventivo è quello di serie (non serve salvarlo nel progetto)."""
    return pulisci_preventivo(d) == pulisci_preventivo({})


def pulisci_materiale(d):
    d = d if isinstance(d, dict) else {}
    return {"prezzo": _num(d.get("prezzo"), 0.0, 100000.0, 0.0),
            "unita": d.get("unita") if d.get("unita") in UNITA else "m2"}


# ======================================================================= archivio locale
class Archivio:
    """costi.json: macchine, generali e prezzi dei materiali. Mai un'eccezione verso chi lo usa."""

    def __init__(self, folder):
        self.path = os.path.join(folder, FILE)
        self.macchine, self.generali, self.materiali = {}, pulisci_generali({}), {}
        self.nota = ""  # "", "riserva", "rovinato"
        self.errore = ""
        self._mtime = None
        self._leggi()
        self._segna()

    def _impronta(self):
        st = os.stat(self.path)
        return (st.st_mtime_ns, st.st_size)

    def _segna(self):
        try:
            self._mtime = self._impronta()
        except OSError:
            self._mtime = None

    def _rileggi(self):
        """Prima di ogni modifica: il file com'è adesso (un'altra finestra di FLC può averlo cambiato), così la modifica
        si aggiunge e non cancella quella dell'altra. Se il file non si legge, resta quello che c'è in memoria."""
        try:
            if os.path.exists(self.path):
                self.macchine, self.generali, self.materiali = self._carica(self.path)
                self._segna()
        except Exception:  # noqa: BLE001 — rovinato: messo da parte, così la copia di riserva buona non viene coperta
            try:
                os.replace(self.path, self.path + time.strftime(".rovinato-%Y%m%d-%H%M%S"))
                self.nota = "rovinato"
            except OSError:
                pass

    def aggiorna_da_file(self):
        """Per chi mostra i valori (apertura della finestra): rilegge solo se il file è cambiato. -> True se ha riletto."""
        try:
            mt = self._impronta()
        except OSError:
            return False
        if mt == self._mtime:
            return False
        self._rileggi()
        return True

    def _carica(self, path):
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        if not isinstance(d, dict):
            raise ValueError("costi: struttura non valida")
        mac = d.get("macchine") if isinstance(d.get("macchine"), dict) else {}
        mat = d.get("materiali") if isinstance(d.get("materiali"), dict) else {}
        materiali = {}
        for k, v in list(mat.items())[:MAX_MATERIALI]:
            nome = _testo(k)
            if nome:
                materiali[nome] = pulisci_materiale(v)
        return ({str(k)[:120]: pulisci_macchina(v) for k, v in mac.items()}, pulisci_generali(d.get("generali")),
                materiali)

    def _leggi(self):
        for path, nota in ((self.path, ""), (self.path + ".bak", "riserva")):
            if not os.path.exists(path):
                continue
            try:
                self.macchine, self.generali, self.materiali = self._carica(path)
                self.nota = nota
                return
            except Exception:  # noqa: BLE001 — file rovinato: messo da parte, si prova la copia
                if path == self.path:
                    try:
                        os.replace(path, path + time.strftime(".rovinato-%Y%m%d-%H%M%S"))
                    except OSError:
                        pass
                self.nota = "rovinato"

    def salva(self):
        try:
            from . import safe_write

            text = json.dumps({"versione": VERSIONE, "macchine": self.macchine, "generali": self.generali,
                               "materiali": self.materiali}, ensure_ascii=False, indent=1)
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            if os.path.exists(self.path):
                try:
                    import shutil

                    shutil.copyfile(self.path, self.path + ".bak")
                except OSError:
                    pass
            safe_write.write_text(self.path, text)
            self.errore = ""
            self._segna()
            return True
        except Exception as exc:  # noqa: BLE001
            self.errore = str(exc)
            return False

    def macchina(self, key):
        return dict(self.macchine.get(key) or pulisci_macchina({}))

    def set_macchina(self, key, d):
        nuovo = pulisci_macchina(d)
        self._rileggi()
        if self.macchine.get(key) == nuovo:
            return True
        self.macchine[str(key)[:120]] = nuovo
        return self.salva()

    def set_generali(self, d):
        nuovo = pulisci_generali(d)
        self._rileggi()
        if nuovo == self.generali:
            return True
        self.generali = nuovo
        return self.salva()

    def materiale(self, nome):
        return dict(self.materiali.get(_testo(nome)) or {})

    def ricorda_materiale(self, nome, prezzo, unita):
        nome = _testo(nome)
        if not nome:
            return False
        nuovo = pulisci_materiale({"prezzo": prezzo, "unita": unita})
        self._rileggi()
        if self.materiali.get(nome) == nuovo:
            return True
        self.materiali.pop(nome, None)
        self.materiali[nome] = nuovo  # l'ultimo usato va in fondo; i più vecchi escono quando sono troppi
        while len(self.materiali) > MAX_MATERIALI:
            self.materiali.pop(next(iter(self.materiali)))
        return self.salva()

    def nomi_materiali(self):
        return sorted(self.materiali, key=str.lower)


# ======================================================================= tempi del lavoro
def tempi(job):
    """Dal lavoro preparato (lo stesso dell'anteprima) -> {"tempo": s, "acceso": s o None, "w": mm, "h": mm}.
    «acceso» è None se la stima riga per riga manca (si userà il tempo intero: per eccesso)."""
    out = {"tempo": 0.0, "acceso": None, "w": 0.0, "h": 0.0}
    if job is None:
        return out
    out["tempo"] = _num(getattr(job, "seconds", 0.0), 0.0, 1e9, 0.0)
    b = getattr(job, "bounds", None)
    try:
        out["w"], out["h"] = max(0.0, float(b.width())), max(0.0, float(b.height()))
    except Exception:  # noqa: BLE001
        pass
    pv = getattr(job, "preview", None)
    try:
        import numpy as np

        segs = np.asarray(getattr(pv, "segs", ()), float)
        t = np.asarray(getattr(pv, "seg_times", ()), float)
        if segs.ndim == 2 and len(segs) == len(t) and len(t):
            t = np.where(np.isfinite(t) & (t > 0), t, 0.0)
            out["acceso"] = min(float(t[segs[:, 5] > 0].sum()), out["tempo"] or float(t.sum()))
    except Exception:  # noqa: BLE001
        out["acceso"] = None
    return out


def pause(secondi, impostazioni):
    """Pause di raffreddamento che un lavoro di `secondi` farà, con le regolazioni di raffreddamento.settings
    (None = spente). Stessa regola dell'invio: una pausa ogni «every_s» di lavoro, saltata se al lavoro mancano meno
    di SKIP_LAST_S. -> (quante, secondi di pausa in tutto)."""
    if not impostazioni:
        return 0, 0.0
    from .raffreddamento import SKIP_LAST_S

    every, durata = float(impostazioni.get("every_s") or 0), float(impostazioni.get("for_s") or 0)
    secondi = _num(secondi, 0.0, 1e9, 0.0)
    if every <= 0 or secondi < SKIP_LAST_S:
        return 0, 0.0
    n = int(math.floor((secondi - SKIP_LAST_S) / every + 1e-9))
    return n, n * durata


# ======================================================================= dal disegno (0.23.17, proposta E)
MAX_CONTORNI = 2000  # oltre, niente conto automatico (tempo): si scrive a mano


def _area_poly(pts):
    x, y = pts[:, 0], pts[:, 1]
    return 0.5 * abs(float((x * (y.take(range(1, len(y) + 1), mode="wrap")) -
                            y * (x.take(range(1, len(x) + 1), mode="wrap"))).sum()))


def _dentro(pt, pts):
    """Punto dentro il poligono (pari-dispari)."""
    import numpy as np

    x, y = pt
    xi, yi = pts[:, 0], pts[:, 1]
    xj, yj = np.roll(xi, 1), np.roll(yi, 1)
    cross = (yi > y) != (yj > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xx = (xj - xi) * (y - yi) / np.where(yj - yi == 0, 1e-300, yj - yi) + xi
    return bool(np.count_nonzero(cross & (x < xx)) % 2)


def pezzi(contorni):
    """Pezzi di un lavoro dai contorni delle forme che si tagliano (livelli Linea con l'uscita accesa).
    contorni: lista di (punti Nx2 in mm, chiuso). Un pezzo è un contorno CHIUSO non contenuto in un altro contorno
    chiuso: fori, scritte e incisioni dentro un pezzo non contano. Due contorni uguali sovrapposti contano una volta.
    -> {"n": pezzi (almeno 1), "area_mm2": area dei pezzi (solo il contorno esterno), "scelti": indici dei contorni
    contati, "chiusi": quanti contorni chiusi, "troppi": True oltre MAX_CONTORNI (allora n = None), "nessuno": True
    se non ci sono contorni chiusi (n = 1, da scrivere a mano)}. Senza Qt."""
    import numpy as np

    chiusi = []
    for k, (pts, closed) in enumerate(contorni or ()):
        try:
            a = np.asarray(pts, float).reshape(-1, 2)
        except (TypeError, ValueError):
            continue
        if closed and len(a) >= 3 and np.isfinite(a).all():
            if np.allclose(a[0], a[-1]):
                a = a[:-1]
            if len(a) >= 3:
                ar = _area_poly(a)
                if ar > 1e-9:
                    chiusi.append((k, a, ar))
    out = {"n": 1, "area_mm2": 0.0, "scelti": [], "chiusi": len(chiusi), "troppi": False, "nessuno": not chiusi}
    if not chiusi:
        return out
    if len(chiusi) > MAX_CONTORNI:
        out.update(n=None, troppi=True)
        return out
    bb = np.array([(a[:, 0].min(), a[:, 1].min(), a[:, 0].max(), a[:, 1].max()) for _k, a, _ar in chiusi])
    aree = np.array([ar for _k, _a, ar in chiusi])
    eps = 1e-6
    scelti, area = [], 0.0
    for i, (k, a, ar) in enumerate(chiusi):
        # candidati: riquadro che contiene il mio e area più grande (a parità di area, uno prima di me: i doppioni)
        cand = np.nonzero((bb[:, 0] <= bb[i, 0] + eps) & (bb[:, 1] <= bb[i, 1] + eps) & (bb[:, 2] >= bb[i, 2] - eps)
                          & (bb[:, 3] >= bb[i, 3] - eps)
                          & ((aree > ar * (1 + 1e-9)) | ((np.abs(aree - ar) <= ar * 1e-9) & (np.arange(len(aree)) < i))))[0]
        step = max(1, len(a) // 8)
        sonde = a[::step][:8]
        contenuto = False
        for j in cand:
            if j == i:
                continue
            b = chiusi[j][1]
            if len(b) == len(a) and abs(aree[j] - ar) <= ar * 1e-9 and \
                    np.allclose(np.sort(b, 0), np.sort(a, 0), atol=1e-6):
                contenuto = True  # stesso contorno due volte
                break
            hit = sum(_dentro(pt, b) for pt in sonde)
            if hit >= max(1, int(len(sonde) * 0.75)):
                contenuto = True
                break
        if not contenuto:
            scelti.append(k)
            area += ar
    out.update(n=max(1, len(scelti)), area_mm2=area, scelti=scelti)
    return out


def resa(area_pezzi_mm2, w_mm, h_mm, margine_mm):
    """Quanta parte della superficie pagata (rettangolo del lavoro + margine) è fatta di pezzi: 0–1, None se la
    superficie è 0. Solo un'informazione: il materiale fra i pezzi è già nel rettangolo."""
    a = area_m2(w_mm, h_mm, margine_mm) * 1e6
    if a <= 0:
        return None
    return min(1.0, max(0.0, float(area_pezzi_mm2 or 0.0) / a))


def watt_stimati(profilo):
    """Consumo alla presa stimato per i laser a DIODO: 40 + 4 × watt ottici, arrotondati a 5 W (tabella dei produttori
    nella proposta E: scarto entro ±30 %, abbastanza perché l'energia pesa pochi centesimi). None per CO2, K40, galvo
    e profili senza watt (nessun dato dei produttori)."""
    if profilo is None or getattr(profilo, "k40_board", "") or getattr(profilo, "galvo", False):
        return None
    if "CO2" in str(getattr(profilo, "optical_power", "") or "").upper():
        return None
    f = getattr(profilo, "laser_watts", None)
    w = f() if callable(f) else None
    if not w or not math.isfinite(w) or w <= 0:
        return None
    return float(5 * round((40.0 + 4.0 * w) / 5.0))


def area_m2(w_mm, h_mm, margine_mm):
    w = _num(w_mm, 0.0, 1e6, 0.0)
    h = _num(h_mm, 0.0, 1e6, 0.0)
    if w <= 0 or h <= 0:
        return 0.0
    m = _num(margine_mm, 0.0, 500.0, 0.0)
    return (w + 2 * m) * (h + 2 * m) / 1e6


# ======================================================================= calcolo
def arrotonda(prezzo, passo):
    """Per eccesso al passo (0 = al centesimo, con il mezzo centesimo per eccesso)."""
    from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

    x = Decimal(repr(round(float(prezzo), 9)))
    if passo and passo > 0:
        st = Decimal(repr(float(passo)))
        return float((x / st).quantize(Decimal(1), rounding=ROUND_CEILING) * st)
    return float(x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


VOCI = ("macchina", "energia", "sorgente", "materiale", "lavoro", "extra")


def calcola(prev, mac, gen, t, quantita=None):
    """prev, mac, gen: dict (puliti qui). t: {"tempo", "acceso", "pause_s", "w", "h"} del lavoro (un giro).
    quantita: per la tabella (None = quella del preventivo). -> dict con le voci e i totali."""
    p, m, g = pulisci_preventivo(prev), pulisci_macchina(mac), pulisci_generali(gen)
    q = p["quantita"] if quantita is None else _num(quantita, 1, 100000, 1, intero=True)
    n = int(math.ceil(q / p["pezzi_lavoro"]))
    tempo = _num(t.get("tempo"), 0.0, 1e9, 0.0)
    acceso = t.get("acceso")
    acceso = tempo if acceso is None else min(_num(acceso, 0.0, 1e9, 0.0), tempo)
    pause_s = _num(t.get("pause_s"), 0.0, 1e9, 0.0)
    if p["superficie"] == "mano":
        area = p["area_m2"]
    else:
        area = area_m2(t.get("w"), t.get("h"), p["margine_mm"])
    v = {}
    v["macchina"] = m["costo_orario"] * (tempo + pause_s) / 3600.0 * n
    v["energia"] = m["watt_presa"] / 1000.0 * tempo / 3600.0 * g["prezzo_kwh"] * n
    v["sorgente"] = (m["sorgente_prezzo"] / m["sorgente_ore"] * acceso / 3600.0 * n) if m["sorgente_ore"] > 0 else 0.0
    if p["unita"] == "foglio":
        v["materiale"] = p["prezzo_materiale"] * n
    else:
        v["materiale"] = p["prezzo_materiale"] * area * (1.0 + p["sfrido"] / 100.0) * n
    v["lavoro"] = g["tariffa_h"] * (p["preparazione_min"] / 60.0 + p["rifinitura_min"] / 60.0 * q)
    v["extra"] = p["extra"] * q
    costo = sum(v.values())
    pezzo = arrotonda(costo / q * (1.0 + g["ricarico"] / 100.0) * (1.0 - p["sconto"] / 100.0), g["arrotonda"])
    netto = round(pezzo * q, 2)
    iva = round(netto * g["iva"] / 100.0, 2)
    return {"quantita": q, "lavori": n, "voci": v, "costo": costo, "costo_pezzo": costo / q, "pezzo": pezzo,
            "netto": netto, "iva": iva, "totale": round(netto + iva, 2), "guadagno": netto - costo,
            "area_m2": area, "tempo": tempo, "acceso": acceso, "pause_s": pause_s,
            "occupata": (tempo + pause_s) * n, "valuta": g["valuta"], "iva_pct": g["iva"]}


def scala(prev, mac, gen, t):
    """La tabella dei prezzi per quantità: SCALA più la quantità del preventivo, senza doppioni, in ordine."""
    q = pulisci_preventivo(prev)["quantita"]
    return [calcola(prev, mac, gen, t, k) for k in sorted(set(SCALA) | {q})]


# ======================================================================= testo e CSV
def soldi(v, valuta="", lingua="it"):
    """12345.6 -> «12.345,60 €» (it, es, fr, pt, de) o «€12,345.60» (en)."""
    v = _num(v, -1e12, 1e12, 0.0)
    s = f"{abs(v):,.2f}"
    if lingua != "en":
        s = s.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    s = ("-" if v < -0.004 else "") + s
    if not valuta:
        return s
    return f"{valuta}{s}" if lingua == "en" else f"{s} {valuta}"


def csv(ris, nomi, tr=lambda s, *a: s.format(*a) if a else s):
    """Il preventivo in CSV (punto e virgola, punto decimale: si apre in tutti i fogli di calcolo).
    nomi: {voce: nome da mostrare}."""
    r = ris
    righe = [tr("voce;importo ({0})", r["valuta"])]
    for k in VOCI:
        righe.append(f"{nomi.get(k, k)};{r['voci'][k]:.2f}")
    for k, nome in (("costo", tr("costo")), ("netto", tr("prezzo netto")), ("iva", tr("IVA")),
                    ("totale", tr("totale")), ("guadagno", tr("guadagno"))):
        righe.append(f"{nome};{r[k]:.2f}")
    righe.append(f"{tr('quantità')};{r['quantita']}")
    righe.append(f"{tr('prezzo per pezzo')};{r['pezzo']:.2f}")
    return "\n".join(righe) + "\n"
