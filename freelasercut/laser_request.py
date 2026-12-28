# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.7 (chiesto da Michele V., Ale 29/11/2026): «Il tuo laser non c'è?». Nessuna parte di questo modulo usa Qt.

Chi non trova il suo laser nell'elenco dei modelli lo può chiedere da lì: scrive marca e modello (e, se li sa,
potenza, area di lavoro e pagina del produttore) e la richiesta arriva al progetto con lo stesso ricevitore dei
rapporti per l'assistenza. Parte SOLO quando la persona preme «Manda», dopo aver visto il testo esatto.

Che cosa parte: quello che la persona ha scritto, la versione di FreeLaserCut, la lingua e l'interfaccia. Se il laser
è collegato e la persona lascia la spunta, anche quello che dice la sua scheda: versione del firmware e impostazioni
numeriche ($$). Mai il nome del computer, la porta, la rete, i file o il disegno: delle risposte della scheda passano
solo le righe e i valori di `board_text`, che scarta nomi di rete, indirizzi e password."""
import json
import os
import re
import tempfile
import urllib.parse
import zipfile

from . import __version__

LIMITS = {"marca": 60, "modello": 80, "potenza": 40, "link": 300, "note": 1500, "contatto": 200}
MAX_SETTINGS = 400
# righe di $I che descrivono il firmware e la scheda; tutte le altre (rete, indirizzi, MAC, nomi) non passano
_INFO_OK = re.compile(r"^\[(?:VER:|OPT:|NEWOPT:|BOARD:|FIRMWARE:|DRIVER[ A-Z]*:|MSG:FW:|MSG:Using machine|LGT)", re.I)
_INFO_NO = re.compile(r"\d+\.\d+\.\d+\.\d+|ssid|passw|hostname|\bmac\b|\bip\b|(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}", re.I)
_NUMBER = re.compile(r"^-?\d+(?:\.\d+)?$")
# impostazioni che in qualche firmware parlano della rete: fuori anche quando il valore è un numero
_NET_SETTINGS = set(range(50, 60)) | set(range(70, 80)) | set(range(300, 400))


def clean(text, limit, lines=False):
    """Il testo scritto dalla persona senza spazi doppi e senza caratteri di controllo, tagliato al limite."""
    t = "".join(ch if ch == "\n" or ch >= " " else " " for ch in str(text or ""))
    if lines:
        t = "\n".join(re.sub(r"[ \t]+", " ", r).strip() for r in t.split("\n"))
        t = re.sub(r"\n{3,}", "\n\n", t).strip()
    else:
        t = re.sub(r"\s+", " ", t).strip()
    return t[:limit].rstrip()


_K40_RE = re.compile(r"lihuiyu|lhystudios|lhymicro|6c6879|\bm[23][\s-]*nano", re.I)


def scheda_k40(marca, modello):
    """0.25.1: ha scritto il nome della scheda delle K40 (Lihuiyu M2 o M3 Nano), non quello di un laser? Per quella c'è
    già un comando a parte. La stessa persona l'aveva chiesta cinque volte (3F5E, 4EE2, 8835, 115A…)."""
    return bool(_K40_RE.search(f"{marca or ''} {modello or ''}"))


def _tokens(text):
    return [t for t in re.split(r"[^a-z0-9]+", str(text or "").lower()) if t]


# ---- «Forse c'è già» (0.23.17, punto L): punteggio senza ruoli -----------------------------------------------------
# Rapporti del 13/12: tre richieste su sei erano per modelli già in catalogo («atezr 20 w plus», «tts -55 pro» con la
# marca «laser engraver», «Longer Ray5 mod Long raise»). La versione di prima si fidava del ruolo delle due caselle e
# di un elenco di parole da ignorare. Ora: le due caselle sono un solo sacco di parole; il peso di ogni parola viene dal
# catalogo (rara = pesa di più); poche regole di sicurezza contro le proposte sbagliate.
GENERICHE = frozenset({
    "laser", "lasers", "engraver", "engravers", "engraving", "cutter", "cutting", "machine", "macchina", "incisore",
    "incisione", "taglio", "graveur", "gravure", "grabador", "grabadora", "gravador", "graviermaschine", "diode",
    "diodo", "mod", "modded", "modificato", "modified", "the", "il", "la", "lo", "le", "di", "de", "del", "con", "and",
    "e", "y", "et", "und", "w", "watt", "watts"})
# parole di «categoria» (pro, max, plus…): contano nel punteggio, ma da sole non bastano a dire quale modello è
CATEGORIA = frozenset({"pro", "max", "plus", "mini", "ultra", "lite", "ir", "duo", "dual", "kit", "new"})
RARA = 12  # una parola «distingue» se sta in al più N/RARA voci del catalogo (almeno 3)
CALO_POTENZA = 1.5  # punti in meno a una voce con una potenza diversa da quella scritta


def _gettoni(text):
    """Parole minuscole; la potenza diventa una parola sola: «20 w», «20W», «20 watt» → «20w»; «5,5 W» → «5.5w»."""
    t = str(text or "").lower().replace(",", ".")
    t = re.sub(r"(\d+(?:\.\d+)?)\s*w(?:atts?)?\b", r" \1w ", t)
    return [x for x in re.split(r"[^a-z0-9.]+", t) if x and x.strip(".")]


def _potenza(t):
    return re.fullmatch(r"\d+(?:\.\d+)?w", t) is not None


def _codice(t):
    """Codice di modello: lettere e cifre insieme (a12, k1, s30, ts2), non una potenza."""
    return bool(re.search(r"[a-z]", t) and re.search(r"\d", t)) and not _potenza(t)


def _forme(ts):
    """Le parole più le unioni di due vicine («tts 55» → «tts55», «ray 5» → «ray5», «diy kit» → «diykit»)."""
    out = set(t.strip(".") for t in ts)
    for a, b in zip(ts, ts[1:]):
        if not _potenza(a) and not _potenza(b):
            out.add((a + b).replace(".", ""))
    return out


_INDICE = {}


def _indice(names, producers):
    """Per un catalogo: forme di ogni voce, quante voci hanno ogni forma, parole conosciute. Tenuto da parte."""
    key = (tuple(names), tuple(producers))
    idx = _INDICE.get(key)
    if idx is None:
        voci = [_forme(_gettoni(f"{p} {n}")) for n, p in zip(names, producers)]
        df = {}
        for f in voci:
            for t in f:
                df[t] = df.get(t, 0) + 1
        idx = (voci, df, set(df))
        _INDICE.clear()
        _INDICE[key] = idx
    return idx


def known(marca, modello, names=None, producers=None):
    """I modelli del catalogo che somigliano a quello scritto (i più vicini, al più quattro): «forse c'è già».
    Le due caselle valgono insieme (chi scrive la marca nel modello o il modello nella marca viene capito).
    Regole: un codice di modello scritto (a12, k1, tts 55) deve esserci nella voce; serve almeno una parola che
    distingue (rara nel catalogo, non una potenza); una marca scritta che il catalogo non conosce = nessuna proposta;
    una potenza diversa abbassa il punteggio."""
    import math

    if names is None:
        from . import machines

        names = [c[0] for c in machines.CATALOG]
        producers = [c[1] for c in machines.CATALOG]
    names = [str(n) for n in names]
    producers = [str(p) for p in (producers or [""] * len(names))]
    if not names:
        return []
    marca, modello = str(marca or "")[:200], str(modello or "")[:200]
    voci, df, noti = _indice(names, producers)
    N = len(names)
    # marca scritta: le sue parole vere (lettere, almeno 3) devono essere conosciute dal catalogo
    in_marca = [t for t in _gettoni(marca) if t not in GENERICHE and t.isalpha() and len(t) >= 3]
    tutte = _gettoni(marca + " " + modello)
    q = list(dict.fromkeys(t.strip(".") for t in tutte if t.strip(".") not in GENERICHE))
    if not q:
        return []
    note_marca = [t for t in in_marca if t in noti]
    unite = "".join(_gettoni(marca)).replace(".", "")
    if len(_gettoni(marca)) > 1 and unite in noti:  # «Algo Laser» staccato = «AlgoLaser», «Two Trees» = «TwoTrees»
        note_marca.append(unite)
        in_marca = [t for t in in_marca if t not in unite] + [unite]
    if in_marca and not note_marca:
        return []
    qf = _forme([t for t in tutte if t.strip(".") not in GENERICHE])
    codici = {t for t in q if _codice(t)}
    for a, b in zip(q, q[1:]):  # codice scritto in due pezzi: «tts 55», «ray 5», «k 1»
        if a.isalpha() and b.isdigit() and (a + b in df or (len(a) <= 4 and a not in df)):
            codici.add(a + b)
    rare = max(3, N // RARA)
    potenze = [t for t in q if _potenza(t)]
    punti = []
    for n, f in zip(names, voci):
        if any(c not in f for c in codici):
            continue
        if note_marca and not any(t in f for t in note_marca):
            continue
        presi = [t for t in qf if t in f]
        # almeno una parola che distingue: rara nel catalogo, non una potenza, non la sola marca. Le unioni di due parole
        # contano solo se sono codici («tts55», «ray5»): «pro max» unito non distingue niente
        # (una parola di categoria vale solo con la marca scritta: «ATEZR … Plus» sì, «pro max plus» da solo no)
        if not any(df[t] <= rare and not _potenza(t) and t not in note_marca and (t not in CATEGORIA or note_marca)
                   and (t in q or _codice(t)) for t in presi):
            continue
        s = sum(math.log((N + 1) / (df[t] + 0.5)) for t in presi)
        punti.append((s, n, f))
    if not punti:
        return []
    # potenza diversa: punti in meno, ma solo se fra i candidati c'è quella scritta (altrimenti nessuna è «giusta»)
    if potenze and any(any(t in f for t in potenze) for _s, _n, f in punti):
        punti = [(s - CALO_POTENZA if any(_potenza(t) for t in f) and not any(t in f for t in potenze) else s, n, f)
                 for s, n, f in punti]
    punti = [(s, n) for s, n, _f in punti]
    best = max(s for s, _n in punti)
    return [n for s, n in punti if s >= best - 1.0][:4]


# ---- 0.23.18 (lotto rapporti 15/12, punto 3): scritte dell'etichetta e area letta dalla scheda ---------------------
# Rapporti veri: «vevor» + «danger», «tts» + «laser radiation avoid», «tts» + «wavelength:450nm». Chi cerca il nome del
# modello sulla macchina trova per prima la targhetta gialla di sicurezza e copia quella. Solo frasi che in un nome di
# modello non ci sono: nessun nome del catalogo deve farle scattare (controllato nella prova).
_ETICHETTA = re.compile(
    r"\b(?:danger|warning|caution|avoid|exposure|pericolo|attenzione|achtung|gefahr|warnung|peligro|danger)\b"
    r"|laser\s*radiation|radiazione\s*laser|laserstrahlung|output\s*power|max(?:imum)?\.?\s*output|wave\s*length"
    r"|lunghezza\s*d['’]?\s*onda|wellenl[aä]nge|\bclass(?:e|se)?\s*(?:4|iv|3b|iiib)\b|\b\d{3,4}\s*nm\b", re.I)


def label_text(marca, modello):
    """True se quello che è stato scritto sembra la scritta di sicurezza dell'etichetta e non il nome del modello."""
    return bool(_ETICHETTA.search(f"{str(marca or '')[:200]} {str(modello or '')[:200]}"))


AREA_TOL = 6.0  # mm: la corsa letta dalla scheda e l'area del catalogo non coincidono sempre (es. 363 contro 358)


def same_area(area, catalog=None, tol=AREA_TOL, text=""):
    """I modelli del catalogo con l'area di lavoro letta dalla scheda ($130 × $131), entro `tol` mm per asse.
    Al più quattro: prima quelli della marca scritta in `text` (410 × 400 lo hanno in tanti), poi i più vicini.
    [] se l'area non si sa."""
    try:
        ax, ay = (float(v) for v in area)
    except (TypeError, ValueError):
        return []
    if not (10.0 <= ax <= 5000.0 and 10.0 <= ay <= 5000.0):
        return []
    if catalog is None:
        from . import machines

        catalog = machines.CATALOG
    parole = set(_gettoni(str(text or "")[:400]))
    out = []
    for c in catalog:
        try:
            dx, dy = abs(float(c[2]) - ax), abs(float(c[3]) - ay)
        except (TypeError, ValueError, IndexError):
            continue
        if dx <= tol and dy <= tol:
            marca = [t for t in _gettoni(c[1]) if t not in GENERICHE]
            scritta = bool(marca) and all(t in parole for t in marca)
            out.append((not scritta, dx + dy, str(c[0])))
    return [n for _s, _d, n in sorted(out)][:4]


def board_text(settings, info):
    """Quello che la scheda dice di sé, ripulito: righe di $I sul firmware e impostazioni numeriche. '' se non c'è."""
    out = []
    for line in info or []:
        line = clean(line, 160)
        if _INFO_OK.match(line) and not _INFO_NO.search(line):
            out.append(line)
    rows = []
    for k, v in (settings or {}).items():
        try:
            n = int(str(k).lstrip("$"))
        except (TypeError, ValueError):
            continue
        v = str(v).strip()
        if n in _NET_SETTINGS or not _NUMBER.match(v):
            continue
        rows.append((n, v))
    out += [f"${n}={v}" for n, v in sorted(rows)[:MAX_SETTINGS]]
    return "\n".join(out)


def package(marca, modello, potenza="", area=(0, 0), link="", note="", scheda="", ui="", lingua=""):
    """La richiesta com'è quando parte: solo queste voci."""
    try:
        ax, ay = (max(0.0, min(float(v), 9999.0)) for v in area)
    except (TypeError, ValueError):
        ax = ay = 0.0
    return {"tipo": "laser nuovo", "marca": clean(marca, LIMITS["marca"]), "modello": clean(modello, LIMITS["modello"]),
            "potenza": clean(potenza, LIMITS["potenza"]), "area": [round(ax, 1), round(ay, 1)],
            "link": clean(link, LIMITS["link"]), "note": clean(note, LIMITS["note"], lines=True),
            "scheda": str(scheda or ""), "versione": __version__, "lingua": clean(lingua, 8),
            "interfaccia": clean(ui, 12)}


def problem(p):
    """Che cosa manca per poterla mandare: 'marca', 'modello', 'link' oppure None."""
    if len(p.get("marca", "")) < 2:
        return "marca"
    if len(p.get("modello", "")) < 2:
        return "modello"
    link = p.get("link", "")
    if link and not re.match(r"^https?://[^\s/]+\.[^\s/]+", link):
        return "link"
    return None


def title(p):
    return "Laser nuovo: {0} {1}".format(p.get("marca", ""), p.get("modello", "")).strip()


def text(p, board=True):
    """Il testo che parte, riga per riga (lo stesso che la finestra mostra prima dell'invio)."""
    rows = [title(p), "Marca: " + p["marca"], "Modello: " + p["modello"]]
    if p["potenza"]:
        rows.append("Potenza: " + p["potenza"])
    if p["area"][0] > 0 and p["area"][1] > 0:
        rows.append("Area di lavoro: {0:g} × {1:g} mm".format(*p["area"]))
    if p["link"]:
        rows.append("Pagina del produttore: " + p["link"])
    if p["note"]:
        rows.append("Note: " + p["note"])
    rows.append(" · ".join(x for x in ("FreeLaserCut " + p["versione"], p["lingua"] and "lingua " + p["lingua"],
                                       p["interfaccia"] and "interfaccia " + p["interfaccia"]) if x))
    if board and p["scheda"]:
        rows += ["", "— Quello che dice la scheda —", p["scheda"]]
    return "\n".join(rows)


def send(p, contact="", sender=None):
    """Manda la richiesta con il ricevitore dei rapporti: uno zip con richiesta.json e richiesta.txt.
    -> (True, codice) | (False, motivo)."""
    from . import diag, support

    code = "LASER-" + diag.new_code().split("-", 1)[-1]
    tmp = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
    tmp.close()
    try:
        with zipfile.ZipFile(tmp.name, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("richiesta.json", json.dumps(p, ensure_ascii=False, indent=1))
            z.writestr("richiesta.txt", text(p))
        user = {"oggetto": title(p), "facevi": text(p, board=False), "aspettavi": "", "successo": "", "frequenza": ""}
        return (sender or support.send)(tmp.name, code, user=user, contact=clean(contact, LIMITS["contatto"]),
                                        summary=text(p))
    except Exception as exc:  # noqa: BLE001  disco pieno, rete, ricevitore
        return False, str(exc)[:200]
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass


def mailto(p):
    """Indirizzo «mailto:» con la richiesta già scritta, per chi non riesce a mandarla dal programma."""
    from . import support

    q = urllib.parse.urlencode({"subject": f"[FLC] {title(p)}", "body": text(p)[:6000]}, quote_via=urllib.parse.quote)
    return f"mailto:{support.SUPPORT_EMAIL}?{q}"
