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
_NO_TOKENS = {"w", "watt", "laser", "pro", "max", "plus", "mini", "ultra", "ir", "the", "il", "la"}


def clean(text, limit, lines=False):
    """Il testo scritto dalla persona senza spazi doppi e senza caratteri di controllo, tagliato al limite."""
    t = "".join(ch if ch == "\n" or ch >= " " else " " for ch in str(text or ""))
    if lines:
        t = "\n".join(re.sub(r"[ \t]+", " ", r).strip() for r in t.split("\n"))
        t = re.sub(r"\n{3,}", "\n\n", t).strip()
    else:
        t = re.sub(r"\s+", " ", t).strip()
    return t[:limit].rstrip()


def _tokens(text):
    return [t for t in re.split(r"[^a-z0-9]+", str(text or "").lower()) if t]


def known(marca, modello, names=None):
    """I modelli del catalogo che somigliano a quello scritto (i più vicini, al più quattro): «forse c'è già»."""
    if names is None:
        from . import machines

        names = [c[0] for c in machines.CATALOG]
    brand = [t for t in _tokens(marca) if len(t) >= 3]
    want = [t for t in _tokens(modello) if t not in brand and (len(t) >= 2 or t.isdigit())]
    strong = [t for t in want if t not in _NO_TOKENS and not re.fullmatch(r"\d+w?", t)]
    if not strong:
        return []
    scored = []
    for n in names:
        have = set(_tokens(n))
        if not all(t in have for t in strong):
            continue
        if brand and not any(t in have for t in brand):
            continue
        if not brand and len(strong) < 2:
            continue
        scored.append((sum(1 for t in want if t in have), n))
    if not scored:
        return []
    best = max(s for s, _ in scored)
    return [n for s, n in scored if s == best][:4]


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
