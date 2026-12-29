# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.18 — «Calibra gli assi»: i conti, senza interfaccia e senza scrivere niente nella scheda.

Progetto: documento interno (parte 1) con le correzioni di
pareri/2026-12-12-riesame-calibra-assi.md. La finestra guidata (ancora da fare, sotto la password delle funzioni in
prova: scrive $100/$101) userà solo queste funzioni per decidere che cosa proporre.

Il dato. La scheda muove l'asse di `chiesta` mm contando chiesta × passi (passi = $100 o $101, passi per mm). Se fra i
due segni si misurano `misurata` mm, i passi per mm veri sono passi × chiesta / misurata.
Unità: mm e passi/mm. Le percentuali sono frazioni (0,02 = 2 %).

L'incertezza. Una lettura fra due segni ha un errore di ± STRUMENTI[strumento] mm (righello 0,5, calibro 0,1: conta
anche dove si mette il centro del segno). Su una macchina a cinghia l'errore vero è di pochi decimi per cento: con un
righello su 100 mm (± 0,5 %) la calibrazione può peggiorare la macchina. Per questo:
  - la distanza di prova è la più lunga che sta nel piano (distanza_prova);
  - se la correzione è più piccola dell'incertezza NON si propone di cambiare («giusta»);
  - fino al 2 % si applica; dal 2 % al 10 % e oltre serve una seconda misura che confermi (conferma);
  - oltre il 10 % si dice la causa probabile (micropassi o puleggia: il doppio o la metà).
Fonte: impostazioni di GRBL 1.1, $100–$102 (passi/mm, conservati nella memoria della scheda):
https://github.com/gnea/grbl/wiki/Grbl-v1.1-Configuration
"""
import math

STRUMENTI = {"righello": 0.5, "calibro": 0.1}  # ± mm di una lettura fra due segni
SOGLIA_NORMALE = 0.02  # fino a qui la correzione si applica dopo una sola misura
SOGLIA_GRANDE = 0.10  # oltre: errore grande (micropassi, puleggia) o misura sbagliata
PASSI_MIN, PASSI_MAX = 1.0, 20000.0  # fuori da qui il valore letto dalla scheda non è credibile
FATTORE_MIN, FATTORE_MAX = 0.4, 2.5  # una misura che chiede di più non è una calibrazione: non si propone mai
QUOTA_CORSA = 0.8  # quanta parte della corsa (meno i margini) usare per la prova
DECIMALI = 3  # GRBL mostra e conserva $100 con tre decimali


def _num(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def distanza_prova(corsa_mm, margine_mm=10.0):
    """La distanza fra i due segni: circa l'80 % della corsa utile, arrotondata in giù a 50 mm (a 10 mm sotto i
    100 mm, per non buttare via distanza sui piani piccoli). None se la corsa non basta nemmeno per 20 mm."""
    corsa, margine = _num(corsa_mm), _num(margine_mm)
    if corsa is None or margine is None or margine < 0:
        return None
    utile = (corsa - 2.0 * margine) * QUOTA_CORSA
    if utile >= 100.0:
        return float(math.floor(utile / 50.0 + 1e-9) * 50)
    if utile >= 20.0:
        return float(math.floor(utile / 10.0 + 1e-9) * 10)
    return None


def incertezza(strumento, distanza_mm):
    """Incertezza relativa di una misura fatta con quello strumento su quella distanza (None se i dati non valgono)."""
    d, u = _num(distanza_mm), STRUMENTI.get(strumento)
    if d is None or d <= 0 or u is None:
        return None
    return u / d


def valuta(chiesta_mm, misurata_mm, passi, strumento="righello"):
    """Una misura di un asse. -> {"esito", "passi", "passi_nuovi", "correzione", "macchina", "incertezza", "causa"}
      esito: "non_valida" (dati senza senso: niente da proporre)
             "giusta"     (la correzione è dentro l'incertezza: non si cambia niente)
             "applica"    (fino al 2 %: si può applicare)
             "conferma"   (dal 2 % al 10 %: serve una seconda misura)
             "grande"     (oltre il 10 %: serve una seconda misura; "causa" dice che cosa è probabile)
      correzione: di quanto cambiano i passi (frazione, + = più passi);  macchina: quanto fa in più o in meno la
      macchina rispetto al chiesto (frazione, − = fa meno strada);  passi_nuovi: arrotondati a tre decimali."""
    c, m, p = _num(chiesta_mm), _num(misurata_mm), _num(passi)
    u = incertezza(strumento, m if m else 0.0)
    out = {"esito": "non_valida", "passi": p, "passi_nuovi": None, "correzione": None, "macchina": None,
           "incertezza": u, "causa": ""}
    if c is None or m is None or p is None or u is None or c <= 0 or m <= 0 or not (PASSI_MIN <= p <= PASSI_MAX):
        return out
    fattore = c / m
    if not (FATTORE_MIN <= fattore <= FATTORE_MAX):
        return out
    nuovi = round(p * fattore, DECIMALI)
    out.update(passi_nuovi=nuovi, correzione=fattore - 1.0, macchina=m / c - 1.0)
    a = abs(fattore - 1.0)
    if a <= u + 1e-9 or nuovi == round(p, DECIMALI):  # 1e-9: 0,1 mm con il calibro sta ancora dentro, in più e in meno
        out["esito"] = "giusta"
        out["passi_nuovi"] = round(p, DECIMALI)
    elif a <= SOGLIA_NORMALE:
        out["esito"] = "applica"
    elif a <= SOGLIA_GRANDE:
        out["esito"] = "conferma"
    else:
        out["esito"] = "grande"
        if abs(fattore - 2.0) <= 0.1 or abs(fattore - 0.5) <= 0.025:
            out["causa"] = "micropassi_o_puleggia"  # la macchina fa la metà o il doppio
    return out


def conferma(prima, seconda):
    """Due misure dello stesso asse (due risultati di valuta, con gli stessi passi di partenza). Se concordano entro
    la somma delle incertezze si usa la media -> risultato con esito "applica" (o "giusta" se la media sta dentro
    l'incertezza); se no -> esito "discordi" (cinghie, pulegge, misura: niente da scrivere)."""
    vuoto = {"esito": "non_valida", "passi": None, "passi_nuovi": None, "correzione": None, "macchina": None,
             "incertezza": None, "causa": ""}
    if not prima or not seconda or prima.get("correzione") is None or seconda.get("correzione") is None:
        return vuoto
    p1, p2 = prima.get("passi"), seconda.get("passi")
    if p1 is None or p2 is None or abs(p1 - p2) > 10 ** -DECIMALI:
        return vuoto
    u = (prima["incertezza"] + seconda["incertezza"])
    c1, c2 = prima["correzione"], seconda["correzione"]
    media = (c1 + c2) / 2.0
    out = dict(vuoto, passi=p1, correzione=media, macchina=1.0 / (1.0 + media) - 1.0, incertezza=u / 2.0,
               causa=prima.get("causa") if prima.get("causa") == seconda.get("causa") else "")
    if abs(c1 - c2) > u:
        out["esito"] = "discordi"
        return out
    nuovi = round(p1 * (1.0 + media), DECIMALI)
    if abs(media) <= u / 2.0 or nuovi == round(p1, DECIMALI):
        out.update(esito="giusta", passi_nuovi=round(p1, DECIMALI))
    else:
        out.update(esito="applica", passi_nuovi=nuovi)
    return out


def corexy(asse_x, asse_y):
    """CoreXY: $100 e $101 sono dei due motori, non degli assi. Si misurano X e Y e si applica UNA correzione uguale
    ai due valori, solo se X e Y concordano entro le incertezze. -> {"esito": "giusta" | "applica" | "meccanica" |
    "non_valida", "correzione", "passi_nuovi": (per $100, per $101)}. I due risultati devono essere già «applicabili»
    (esito "giusta" o "applica": le correzioni grandi passano prima da conferma)."""
    out = {"esito": "non_valida", "correzione": None, "passi_nuovi": None}
    for v in (asse_x, asse_y):
        if not v or v.get("esito") not in ("giusta", "applica") or v.get("correzione") is None:
            return out
    cx, cy = asse_x["correzione"], asse_y["correzione"]
    u = asse_x["incertezza"] + asse_y["incertezza"]
    if abs(cx - cy) > u:
        out.update(esito="meccanica", correzione=None)  # X e Y chiedono correzioni diverse: non sono i passi
        return out
    media = (cx + cy) / 2.0
    out["correzione"] = media
    nuovi = (round(asse_x["passi"] * (1.0 + media), DECIMALI), round(asse_y["passi"] * (1.0 + media), DECIMALI))
    fermi = (round(asse_x["passi"], DECIMALI), round(asse_y["passi"], DECIMALI))
    if abs(media) <= u / 2.0 or nuovi == fermi:
        out.update(esito="giusta", passi_nuovi=fermi)
    else:
        out.update(esito="applica", passi_nuovi=nuovi)
    return out


# ------------------------------------------------------------------ 0.23.19: struttura della macchina e decisione
CINEMATICHE = ("corexy", "cartesiana", "ignota")


def cinematica(info_righe=(), modello="", profilo_kin="", corexy_noti=()):
    """Com'è fatta la macchina. -> "corexy" | "cartesiana" | "ignota".
    CoreXY se lo dice la scheda (lettera C nel primo campo di [OPT:…], GRBL report.c:385-386 e grblHAL report.c:939;
    oppure riga [KINEMATICS:CoreXY…] di grblHAL, kinematics/corexy.c:240), se il modello è fra quelli noti, o se l'ha
    detto la persona. Cartesiana SOLO se l'ha detto la persona: dalla scheda non si può sapere (una cartesiana non
    scrive niente). Tutto il resto: ignota."""
    for riga in info_righe or ():
        s = str(riga).strip()
        up = s.upper()
        if up.startswith("[OPT:"):
            primo = s[5:].split(",", 1)[0].split("+", 1)[0]
            if "C" in primo:
                return "corexy"
        if up.startswith("[KINEMATICS:") and "COREXY" in up.replace(" ", ""):
            return "corexy"
    if modello and modello in (corexy_noti or ()):
        return "corexy"
    if profilo_kin in ("corexy", "cartesiana"):
        return profilo_kin
    return "ignota"


def _finale(v):
    """Un risultato per asse (di valuta o di conferma) è definitivo? (non serve una seconda misura)"""
    return bool(v) and v.get("esito") in ("giusta", "applica")


def decidi(cin, rx=None, ry=None):
    """Che cosa scrivere, dai risultati finali dei due assi (rx per X, ry per Y; None = asse non misurato).
    -> {"esito", "passi_nuovi": (x, y) | None, "correzione": (cx, cy) | None}
      esito: "niente"           (tutto giusto: non si scrive)
             "applica"          (passi_nuovi da scrivere)
             "domanda"          (struttura ignota e X, Y discordi: si chiede alla persona com'è fatta)
             "meccanica"        (CoreXY con X e Y discordi: non sono i passi)
             "discordi"         (le due prove dello stesso asse non concordano)
             "conferma"         (un asse chiede una seconda misura prima di decidere)
             "serve_altro_asse" (CoreXY o ignota con un solo asse misurato)
             "non_valida"       (dati senza senso)
    Regole: con CoreXY o struttura ignota $100 e $101 cambiano sempre
    dello stesso fattore; solo con la cartesiana detta dalla persona gli assi sono indipendenti."""
    out = {"esito": "non_valida", "passi_nuovi": None, "correzione": None}
    misurati = [v for v in (rx, ry) if v is not None]
    if not misurati:
        return out
    for v in misurati:
        e = v.get("esito")
        if e == "non_valida":
            return out
        if e == "discordi":
            out["esito"] = "discordi"
            return out
        if e in ("conferma", "grande"):
            out["esito"] = "conferma"
            return out
        if not _finale(v):
            return out
    if cin == "cartesiana":
        px = rx["passi_nuovi"] if rx else None
        py = ry["passi_nuovi"] if ry else None
        cambia = [v for v in misurati if v["esito"] == "applica"]
        if not cambia:
            out.update(esito="niente", passi_nuovi=None)
            return out
        out.update(esito="applica", passi_nuovi=(px, py),
                   correzione=(rx["correzione"] if rx and rx["esito"] == "applica" else 0.0,
                               ry["correzione"] if ry and ry["esito"] == "applica" else 0.0))
        return out
    if rx is None or ry is None:
        out["esito"] = "serve_altro_asse"
        return out
    c = corexy(rx, ry)
    if c["esito"] == "meccanica":
        out["esito"] = "meccanica" if cin == "corexy" else "domanda"
        return out
    if c["esito"] == "giusta":
        out["esito"] = "niente"
        return out
    if c["esito"] != "applica":
        return out
    out.update(esito="applica", passi_nuovi=c["passi_nuovi"], correzione=(c["correzione"], c["correzione"]))
    return out


def comando(asse, passi):
    """La riga da mandare alla scheda: "$100=80.159" per X, "$101=…" per Y. None se asse o valore non valgono."""
    n = {"X": 100, "Y": 101}.get(str(asse).upper())
    p = _num(passi)
    if n is None or p is None or not (PASSI_MIN <= p <= PASSI_MAX):
        return None
    return f"${n}={p:.{DECIMALI}f}"


def scritto(voluto, riletto):
    """Dopo la scrittura si rilegge «$$»: la scheda ha preso il valore? (uguale entro l'ultimo decimale)"""
    a, b = _num(voluto), _num(riletto)
    return a is not None and b is not None and abs(a - b) <= 1.5 * 10 ** -DECIMALI


def segni(asse, inizio, distanza_mm, lunghezza_mm=20.0):
    """Le due righe sottili da incidere, perpendicolari all'asse da misurare, a `distanza_mm` l'una dall'altra, a
    partire dal punto `inizio` (x, y) del piano: [((x0, y0), (x1, y1)), ((x0, y0), (x1, y1))]. Si misura fra i centri
    delle due righe, in un punto qualsiasi: la larghezza del segno si annulla."""
    d, l = _num(distanza_mm), _num(lunghezza_mm)
    try:
        x, y = float(inizio[0]), float(inizio[1])
    except (TypeError, ValueError, IndexError):
        return None
    if d is None or l is None or d <= 0 or l <= 0 or str(asse).upper() not in ("X", "Y"):
        return None
    if str(asse).upper() == "X":
        return [((x, y), (x, y + l)), ((x + d, y), (x + d, y + l))]
    return [((x, y), (x + l, y)), ((x, y + d), (x + l, y + d))]
