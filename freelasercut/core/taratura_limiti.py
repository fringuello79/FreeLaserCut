# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.12 — «Taratura in un colpo»: i limiti di sicurezza, in energia e non in percentuale.

Perché (Ale, 5/12/2026, Longer B1 40W, compensato 3 mm): la scala del primo giro arrivava al 100 % qualunque fossero
laser e velocità. A 1500 mm/min con 46 W sono 18 J/mm²: venti volte un'incisione normale. Il pezzo si è bucato e la
macchina è andata in protezione. La percentuale da sola non dice quanta energia arriva sul materiale.

Il dato: energia per superficie di un riempimento, J/mm² = watt ottici × potenza% / 100 / (velocità in mm/s ×
interlinea in mm) × passate. È la grandezza con cui si confrontano macchine diverse.

Da dove vengono i numeri: dalle tabelle ufficiali dei produttori (freeburn/tabelle-ufficiali-dati.md nel progetto,
lette il 1/12/2026), riga per riga qui sotto con la fonte. Solo le righe di incisione che dichiarano l'interlinea
(senza, l'energia non si può calcolare).
- Riferimento del materiale = il 75° percentile delle energie ufficiali di incisione (la parte alta di quello che i
  produttori usano per incidere quel materiale).
- Primo giro: da 1/30 del tetto fino a TETTO_VOLTE (3) volte il riferimento. Per il legno fa 2,9 J/mm².
- Mai oltre MASSIMO_VOLTE (6) volte il riferimento in tutto (potenza × passate), nemmeno nei giri dopo.
- Mai oltre un terzo dell'energia di taglio di quello spessore. Dalle righe ufficiali di taglio si prende l'energia
  più bassa che taglia, per mm di spessore (J/mm per mm = J/mm² di parete tagliata): è il laser più efficiente,
  quindi il limite più prudente. Per confrontarla con un riempimento la si spalma sulla larghezza del solco: il lato
  più largo del punto del laser dichiarato nel profilo (fra 0,08 e 0,2 mm; 0,15 se non si sa).
- Materiali senza tabella di incisione (sughero, ardesia, «altro»): il riferimento più basso fra i materiali noti;
  «altro», per il taglio, il limite più basso a quello spessore. Pietra e alluminio anodizzato non si tagliano:
  solo i primi due limiti.
- Spessore non indicato: il più sottile che compare nelle tabelle di taglio di quel materiale.

Niente Qt. I conti si provano numericamente in tests/test_v2312_taratura_energia.py.
"""
from dataclasses import dataclass

TETTO_VOLTE = 3.0  # primo giro: fino a 3 volte l'incisione ufficiale
MASSIMO_VOLTE = 6.0  # in tutto (potenza × passate), anche nei giri dopo
SCALA_GIU = 30.0  # il primo giro parte da 1/30 del suo tetto
PARTE_DEL_TAGLIO = 1.0 / 3.0
SOLCO_MIN, SOLCO_MAX, SOLCO_IGNOTO = 0.08, 0.2, 0.15  # mm
POTENZA_COMODA = 20.0  # %: dove conviene che cada il riferimento (il diodo sotto il 10 % è poco regolare)
POTENZA_BASSA = 10.0  # %: sotto, si propone una velocità più alta

_AC2 = "Acmer P2 (PDF ufficiale dei parametri)"
_AC3 = "Acmer P3 (PDF ufficiale dei parametri)"
_AL = "AlgoLaser (pagina ufficiale dei materiali)"
_GE = "Genmitsu L8 (tabella ufficiale SainSmart)"
_AT = "Atomstack A30 Pro / A40 Pro (tabelle ufficiali)"
_SC = "Sculpfun (foglio ufficiale dei parametri)"
_LO = "Longer Ray5 / B1 (PDF ufficiali dei profili)"
_CR = "Creality Falcon (pagina ufficiale dei materiali)"

# incisione: (fonte, watt, mm/min, interlinea mm, potenza %)
INCISIONE = {
    "legno": [(_AC2, 10, 8000, 0.09, 100), (_AC2, 20, 10000, 0.11, 100), (_AC2, 33, 13000, 0.12, 100),
              (_AC3, 24, 28000, 0.1, 100), (_AC3, 48, 40000, 0.14, 80),
              (_AL, 22, 25000, 0.05, 100), (_AL, 22, 25000, 0.05, 100), (_AL, 22, 25000, 0.1, 100),
              (_AL, 22, 10000, 0.1, 100), (_AL, 22, 20000, 0.1, 100), (_AL, 22, 15000, 0.1, 100),
              (_AL, 40, 25000, 0.1, 100), (_AL, 40, 30000, 0.1, 100), (_AL, 40, 25000, 0.1, 100),
              (_GE, 20, 25000, 0.1, 100), (_GE, 20, 25000, 0.1, 100), (_GE, 40, 35000, 0.1, 100),
              (_AT, 33, 6000, 0.1, 20), (_AT, 33, 5000, 0.1, 20), (_AT, 40, 8000, 0.1, 20), (_AT, 40, 7000, 0.1, 20)],
    "mdf": [(_AC2, 10, 20000, 0.09, 100), (_AC2, 20, 20000, 0.11, 80), (_AC2, 33, 20000, 0.12, 65),
            (_AC3, 24, 30000, 0.1, 60), (_AC3, 48, 40000, 0.14, 80), (_AL, 22, 40000, 0.05, 100),
            (_AL, 22, 15000, 0.1, 100), (_AL, 40, 30000, 0.1, 100), (_GE, 20, 30000, 0.1, 60),
            (_GE, 40, 35000, 0.1, 80), (_AT, 33, 6000, 0.085, 20), (_AT, 40, 10000, 0.085, 20)],
    "cartone": [(_AC2, 10, 20000, 0.09, 100), (_AC2, 20, 20000, 0.11, 75), (_AC2, 33, 20000, 0.12, 60),
                (_AL, 22, 40000, 0.05, 100), (_AL, 22, 30000, 0.1, 100), (_AL, 40, 30000, 0.1, 70),
                (_GE, 20, 30000, 0.1, 60), (_GE, 40, 35000, 0.1, 80), (_AT, 33, 3000, 0.1, 15),
                (_AT, 40, 8000, 0.1, 30)],
    "carta": [(_AC2, 10, 20000, 0.09, 100), (_AC2, 20, 20000, 0.11, 80), (_AC2, 33, 20000, 0.12, 65),
              (_AC3, 24, 30000, 0.1, 100), (_AC3, 48, 40000, 0.14, 40), (_GE, 20, 17000, 0.1, 100),
              (_GE, 40, 25000, 0.1, 100), (_AT, 33, 7000, 0.1, 15), (_AT, 33, 3000, 0.125, 13),
              (_AT, 40, 9000, 0.1, 30), (_AT, 40, 10000, 0.1, 27)],
    "pelle": [(_AC2, 10, 20000, 0.09, 80), (_AC2, 20, 20000, 0.11, 50), (_AC2, 33, 20000, 0.12, 40),
              (_AC3, 24, 30000, 0.1, 60), (_AC3, 48, 40000, 0.14, 100), (_AL, 22, 50000, 0.05, 100),
              (_AL, 22, 30000, 0.1, 100), (_AL, 40, 30000, 0.1, 100), (_AT, 33, 6000, 0.1, 20),
              (_AT, 40, 10000, 0.1, 45)],
    "acrilico_scuro": [(_AC2, 10, 20000, 0.09, 100), (_AC2, 20, 20000, 0.11, 60), (_AC2, 33, 20000, 0.12, 40),
                       (_AC3, 24, 30000, 0.1, 60), (_AC3, 48, 35000, 0.14, 80), (_AL, 22, 20000, 0.1, 100),
                       (_AL, 22, 20000, 0.1, 100), (_AL, 40, 25000, 0.1, 100), (_GE, 20, 30000, 0.1, 60),
                       (_GE, 40, 35000, 0.1, 80), (_AT, 33, 6000, 0.1, 50), (_AT, 40, 8000, 0.1, 50)],
    # «ardesia, pietra scura»: le tabelle hanno solo «Rock» e «Cobblestone» (0,3–2,0 J/mm²), non l'ardesia: resta
    # fra i materiali senza tabella e parte dal riferimento più basso (deciso con Ale il 5/12/2026)
    "anodizzato": [(_AC2, 10, 6000, 0.08, 100), (_AC2, 20, 10000, 0.09, 100), (_AC2, 33, 15000, 0.09, 100),
                   (_AC3, 24, 20000, 0.1, 100), (_AC3, 48, 30000, 0.14, 100)],
}

# taglio: (fonte, watt, spessore mm, mm/min, potenza %, passate)
TAGLIO = {
    "legno": [(_SC, 5, 3, 240, 80, 1), (_SC, 10, 3, 480, 100, 1), (_SC, 20, 3, 700, 70, 1), (_SC, 11, 3, 480, 100, 1),
              (_SC, 22, 3, 780, 100, 1), (_SC, 33, 3, 960, 90, 1), (_SC, 20, 3, 600, 100, 1), (_SC, 40, 3, 1100, 100, 1),
              (_SC, 5, 3, 240, 100, 1), (_SC, 10, 3, 420, 100, 1), (_SC, 5, 6, 210, 100, 2), (_SC, 10, 6, 290, 100, 2),
              (_SC, 20, 6, 400, 80, 1), (_SC, 11, 6, 180, 90, 1), (_SC, 22, 6, 360, 90, 1), (_SC, 33, 6, 420, 90, 1),
              (_SC, 20, 6, 300, 100, 1), (_SC, 40, 6, 500, 100, 1), (_SC, 10, 6, 180, 100, 1),
              (_LO, 5, 2, 300, 100, 1), (_LO, 5, 4, 100, 100, 1), (_LO, 10, 2, 500, 100, 1), (_LO, 10, 3, 350, 100, 1),
              (_LO, 10, 4, 180, 100, 1), (_LO, 20, 2, 800, 100, 1), (_LO, 20, 3, 700, 100, 1), (_LO, 20, 5, 450, 100, 1),
              (_LO, 20, 6, 300, 100, 1), (_LO, 30, 2, 1000, 100, 1), (_LO, 30, 3, 800, 100, 1), (_LO, 30, 5, 480, 100, 1),
              (_LO, 30, 6, 320, 100, 1),
              (_CR, 5, 2, 250, 100, 1), (_CR, 10, 2, 350, 100, 1), (_CR, 10, 4, 200, 100, 1), (_CR, 10, 5, 150, 100, 1),
              (_CR, 22, 2, 700, 100, 1), (_CR, 22, 3, 550, 100, 1), (_CR, 22, 5, 400, 100, 1), (_CR, 40, 2, 1000, 100, 1),
              (_CR, 40, 3, 850, 100, 1), (_CR, 40, 5, 700, 100, 1), (_CR, 10, 3, 350, 100, 1), (_CR, 20, 2, 600, 100, 1),
              (_CR, 20, 3, 500, 100, 1), (_CR, 20, 4, 400, 100, 1), (_CR, 20, 5, 200, 100, 1), (_CR, 60, 2, 1200, 100, 1),
              (_CR, 60, 3, 1100, 100, 1), (_CR, 60, 5, 900, 100, 1),
              (_AC2, 10, 4, 200, 100, 1), (_AC2, 10, 6, 120, 100, 1), (_AC2, 20, 4, 300, 100, 1), (_AC2, 20, 6, 200, 100, 1),
              (_AC2, 33, 4, 500, 100, 1), (_AC2, 33, 6, 400, 100, 1), (_AC3, 24, 3, 800, 100, 1), (_AC3, 24, 4, 600, 100, 1),
              (_AC3, 24, 6, 300, 100, 1), (_AC3, 48, 2, 1800, 100, 1), (_AC3, 48, 3, 1200, 100, 1),
              (_AC3, 48, 4, 1000, 100, 1), (_AC3, 48, 6, 600, 100, 1),
              (_AL, 22, 4, 400, 100, 1), (_AL, 22, 6, 300, 100, 1), (_AL, 22, 3, 700, 100, 1), (_AL, 22, 5, 300, 100, 1),
              (_AL, 40, 2, 1200, 100, 1), (_AL, 40, 3, 750, 100, 1), (_AL, 40, 4, 700, 100, 1), (_AL, 40, 5, 700, 100, 1),
              (_AL, 40, 6, 400, 100, 1), (_GE, 20, 5, 350, 100, 1), (_GE, 40, 5, 520, 100, 1)],
    "mdf": [(_SC, 5, 2.7, 200, 100, 4), (_SC, 10, 2.7, 420, 100, 3), (_SC, 20, 2.7, 410, 100, 1), (_SC, 11, 2.7, 180, 70, 1),
            (_SC, 22, 2.7, 300, 100, 1), (_SC, 33, 2.7, 800, 100, 1), (_SC, 20, 2.7, 400, 100, 2), (_SC, 40, 2.7, 800, 100, 1),
            (_SC, 5, 2.7, 240, 100, 4), (_SC, 10, 2.7, 240, 100, 2), (_SC, 20, 5, 400, 100, 2), (_SC, 33, 5, 300, 100, 1),
            (_SC, 40, 5, 300, 100, 1), (_LO, 20, 5, 160, 100, 1), (_LO, 30, 5, 360, 100, 1),
            (_AC2, 10, 2, 200, 100, 1), (_AC2, 10, 3, 180, 100, 2), (_AC2, 20, 2, 500, 100, 1), (_AC2, 20, 3, 300, 100, 1),
            (_AC2, 33, 2, 800, 100, 1), (_AC2, 33, 3, 700, 100, 1), (_AC2, 33, 5, 200, 100, 1), (_AC3, 24, 3, 500, 100, 1),
            (_AC3, 48, 3, 1300, 100, 1), (_AL, 22, 3, 200, 100, 1), (_AL, 22, 5, 200, 100, 2), (_AL, 40, 3, 900, 100, 1),
            (_AL, 40, 5, 500, 100, 1)],
    "cartone": [(_LO, 30, 3, 3000, 100, 1), (_LO, 5, 2, 1000, 100, 2), (_AL, 22, 1, 1200, 100, 1), (_AL, 22, 2, 500, 100, 1),
                (_AL, 22, 3, 300, 100, 1), (_AL, 40, 1, 3000, 100, 1), (_AL, 40, 2, 1400, 100, 1), (_AL, 40, 3, 800, 100, 1),
                (_GE, 20, 3, 300, 100, 1), (_GE, 40, 3, 450, 100, 1), (_GE, 20, 6, 100, 100, 1), (_GE, 40, 6, 750, 100, 1)],
    "carta": [(_LO, 5, 0.15, 3000, 80, 1), (_LO, 10, 0.1, 5000, 100, 1), (_LO, 20, 0.1, 5000, 40, 1),
              (_LO, 30, 0.1, 9000, 100, 1), (_CR, 5, 0.2, 2000, 100, 1), (_CR, 10, 0.2, 3500, 100, 1),
              (_CR, 22, 0.2, 4000, 80, 1), (_CR, 40, 0.2, 4000, 40, 1), (_CR, 10, 0.2, 3500, 100, 1),
              (_CR, 20, 0.2, 4000, 90, 1), (_CR, 60, 0.2, 4000, 30, 1), (_AC2, 10, 1, 1500, 100, 1),
              (_AC2, 33, 1, 4500, 100, 1), (_AT, 33, 0.6, 2000, 80, 1), (_AT, 40, 0.6, 5000, 80, 1)],
    "pelle": [(_LO, 5, 0.7, 500, 100, 1), (_LO, 10, 0.5, 1500, 70, 1), (_LO, 20, 0.5, 2500, 70, 1), (_LO, 30, 0.5, 4000, 100, 1),
              (_CR, 5, 0.65, 800, 100, 1), (_CR, 10, 0.65, 1500, 100, 1), (_CR, 22, 0.65, 2000, 100, 1),
              (_CR, 40, 0.65, 4000, 70, 1), (_CR, 10, 0.65, 1500, 100, 1), (_CR, 60, 0.65, 4000, 60, 1),
              (_AC2, 10, 1, 1500, 100, 1), (_AC2, 33, 1, 4500, 100, 1), (_AL, 22, 1.5, 600, 100, 1), (_AL, 22, 2, 600, 100, 1),
              (_AL, 40, 1.2, 1700, 100, 1), (_AL, 40, 1.5, 1400, 100, 1), (_AT, 33, 5, 1000, 60, 5), (_AT, 40, 5, 2000, 80, 5)],
    "sughero": [(_LO, 20, 5, 500, 100, 1), (_AT, 33, 15, 500, 100, 1), (_AT, 40, 20, 600, 100, 1)],
    "acrilico_scuro": [(_LO, 5, 2, 120, 100, 2), (_LO, 10, 3, 180, 100, 1), (_LO, 20, 3, 300, 100, 1), (_LO, 30, 3, 360, 100, 1),
                       (_CR, 5, 4.5, 120, 100, 4), (_CR, 10, 4.5, 120, 100, 2), (_CR, 22, 4.6, 120, 100, 1),
                       (_CR, 40, 4.6, 180, 100, 1), (_AC2, 10, 2, 150, 100, 1), (_AC2, 10, 4, 150, 100, 2),
                       (_AC2, 20, 2, 200, 100, 1), (_AC2, 20, 4, 100, 100, 1), (_AC2, 33, 2, 400, 100, 1),
                       (_AC2, 33, 4, 200, 100, 1), (_AC3, 24, 3, 300, 100, 1), (_AC3, 48, 3, 500, 100, 1),
                       (_AL, 22, 5, 100, 100, 1), (_AL, 40, 3.5, 500, 100, 1), (_AL, 40, 5, 250, 100, 1),
                       (_GE, 20, 5, 100, 100, 2), (_GE, 40, 5, 150, 100, 1)],
}
NON_SI_TAGLIA = ("ardesia", "anodizzato")  # pietra e metallo: il diodo non li taglia e non bruciano
SENZA_TABELLA = ("sughero", "ardesia", "altro")  # incisione: nessuna riga ufficiale con l'interlinea


def energia(watt, potenza, mm_min, interlinea, passate=1):
    """J/mm² di un riempimento."""
    v = float(mm_min) / 60.0
    if v <= 0 or float(interlinea) <= 0:
        return float("inf")
    return float(watt) * float(potenza) / 100.0 / (v * float(interlinea)) * max(1, int(passate))


def potenza_per(e, watt, mm_min, interlinea, passate=1):
    """La potenza (%) che dà l'energia e (J/mm² in tutto, su «passate» passate). Può superare 100: decide chi chiama."""
    w = float(watt)
    if w <= 0:
        return 0.0
    return float(e) * (float(mm_min) / 60.0) * float(interlinea) / w * 100.0 / max(1, int(passate))


def _percentile(valori, q):
    v = sorted(valori)
    if not v:
        return None
    k = (len(v) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def energie_ufficiali(materiale):
    return [energia(w, p, v, d) for _f, w, v, d, p in INCISIONE.get(materiale, [])]


def riferimento(materiale):
    """J/mm²: la parte alta (75° percentile) delle incisioni ufficiali del materiale; senza tabella, il più basso."""
    if materiale in INCISIONE:
        return _percentile(energie_ufficiali(materiale), 0.75)
    return min(_percentile(energie_ufficiali(m), 0.75) for m in INCISIONE)


def parete_min(materiale):
    """J/mm² di parete tagliata: l'energia di taglio più bassa delle righe ufficiali, per mm di spessore."""
    righe = TAGLIO.get(materiale)
    if not righe:
        return None
    return min(w * p / 100.0 / (v / 60.0) * n / s for _f, w, s, v, p, n in righe)


def spessore_minimo(materiale):
    righe = TAGLIO.get(materiale)
    return min(s for _f, _w, s, _v, _p, _n in righe) if righe else None


def solco(profile):
    """Larghezza del solco (mm) per spalmare l'energia di taglio: il lato più largo del punto del laser."""
    try:
        s = max(float(getattr(profile, "spot_x_mm", 0) or 0), float(getattr(profile, "spot_y_mm", 0) or 0))
    except (TypeError, ValueError):
        s = 0.0
    if s <= 0:
        return SOLCO_IGNOTO
    return min(max(s, SOLCO_MIN), SOLCO_MAX)


def tetto_taglio(materiale, spessore, larghezza_solco):
    """J/mm²: un terzo dell'energia che taglia quello spessore, spalmata sul solco. None = il materiale non si taglia.
    -> (limite, spessore usato)."""
    if materiale in NON_SI_TAGLIA:
        return None, None
    candidati = [materiale] if materiale in TAGLIO else list(TAGLIO)  # «altro»: il più prudente fra tutti
    migliore = None
    for m in candidati:
        s = float(spessore or 0)
        if s <= 0:
            s = spessore_minimo(m)
        lim = parete_min(m) * s * PARTE_DEL_TAGLIO / float(larghezza_solco)
        if migliore is None or lim < migliore[0]:
            migliore = (lim, s)
    return migliore


@dataclass
class Limiti:
    materiale: str
    riferimento: float  # J/mm²: l'incisione ufficiale (parte alta)
    giro1: float  # J/mm²: tetto del primo giro
    massimo: float  # J/mm²: mai oltre, in tutto (potenza × passate)
    taglio: object  # J/mm²: il terzo dell'energia di taglio, o None
    spessore: object  # mm usati per il taglio (None se il materiale non si taglia)

    def scalati(self, fattore):
        """Dopo una fermata: tutto più basso."""
        f = float(fattore)
        return Limiti(self.materiale, self.riferimento, self.giro1 * f, self.massimo * f, self.taglio, self.spessore)


def limiti(materiale, spessore=0.0, larghezza_solco=SOLCO_IGNOTO):
    rif = riferimento(materiale)
    taglio, usato = tetto_taglio(materiale, spessore, larghezza_solco)
    giro1, massimo = TETTO_VOLTE * rif, MASSIMO_VOLTE * rif
    if taglio is not None:
        giro1, massimo = min(giro1, taglio), min(massimo, taglio)
    return Limiti(materiale, rif, giro1, massimo, taglio, usato)


def velocita_di_prova(watt, materiale, interlinea, mm_min, massima=None):
    """Se alla velocità del livello il riferimento cade sotto POTENZA_BASSA %, la velocità (mm/min, a passi di 500)
    che lo porta intorno a POTENZA_COMODA %. None = la velocità del livello va bene (o i watt non si sanno)."""
    w = float(watt or 0)
    if w <= 0 or float(interlinea) <= 0:
        return None
    rif = riferimento(materiale)
    if potenza_per(rif, w, mm_min, interlinea) >= POTENZA_BASSA:
        return None
    v = POTENZA_COMODA / 100.0 * w / (rif * float(interlinea)) * 60.0
    v = round(v / 500.0) * 500.0
    if massima:
        v = min(v, float(massima))
    return v if v > float(mm_min) * 1.2 else None
