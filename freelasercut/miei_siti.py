# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.18 — «I miei siti»: una rubrica di siti scelti dall'utente (generatori di scatole, immagini, caratteri…).

Proposta di universalecinema-boop (issue #42), approvata da Ale il 15/12/2026 (documento di progetto). Qui solo i
dati e i conti, senza finestre: la rubrica, i controlli sugli indirizzi, il file di scambio e la sorveglianza della
cartella dei download che propone di importare il file appena scaricato.

Regole:
  - l'elenco parte vuoto: nessun sito di terzi messo dal programma;
  - si apre solo il browser di sistema, mai una pagina dentro FreeLaserCut; solo indirizzi https:// (gli altri si
    rifiutano dicendo perché, anche da un file importato);
  - la cartella dei download si guarda solo dopo un clic su un sito e per un tempo limitato, poi si smette; si
    considerano solo i file nati dopo il clic, completi (niente .crdownload/.part, misura ferma) e importabili;
  - niente si importa senza un clic dell'utente; il file passa dalla strada normale di «Importa»;
  - l'elenco sta nelle impostazioni del programma: mai nei rapporti, nei profili delle macchine o in Galleria.
"""
import json
import os
import time
from urllib.parse import urlsplit

from .i18n import tr

MAX_SITI = 60
MAX_NOME = 60
MAX_GRUPPO = 40
MAX_URL = 2000
FILE_EXT = ".flcsiti"
FILE_TYPE = "freelasercut-siti"
FILE_VERSION = 1
MAX_FILE = 256 * 1024
CHIAVE = "miei_siti/elenco"  # nelle impostazioni del programma (QSettings)
CHIAVE_CARTELLA = "miei_siti/cartella"
MINUTI = 15  # per quanto si guarda la cartella dei download dopo un clic su un sito
# file che FreeLaserCut sa importare (gli stessi di File → Importa, senza i circuiti stampati)
IMPORTABILI = (".svg", ".dxf", ".lbrn2", ".lbrn", ".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".gif", ".webp",
               ".flcut")
# download non ancora finiti (Chrome, Edge, Firefox, Safari, Opera)
A_META = (".crdownload", ".part", ".partial", ".download", ".tmp", ".opdownload")


def controlla_url(url):
    """-> (indirizzo pulito, "") se va bene, ("", motivo) se no. Solo https://, con un nome di sito vero (con il
    punto), senza spazi, senza nome e password dentro l'indirizzo."""
    if not isinstance(url, str):
        return "", tr("l'indirizzo non è un testo")
    u = url.strip()
    if not u:
        return "", tr("manca l'indirizzo")
    if len(u) > MAX_URL:
        return "", tr("indirizzo troppo lungo")
    if any(c.isspace() for c in u) or any(ord(c) < 32 for c in u):
        return "", tr("l'indirizzo contiene spazi")
    if "://" not in u and not u.lower().startswith(("javascript:", "file:", "data:", "mailto:")):
        u = "https://" + u  # «boxes.py» scritto senza https://
    try:
        p = urlsplit(u)
        host = p.hostname or ""
        port = p.port  # un numero di porta sbagliato solleva ValueError
    except ValueError:
        return "", tr("indirizzo non valido")
    if p.scheme.lower() != "https":
        return "", tr("si aprono solo indirizzi https:// (sicuri)")
    if p.username or p.password:
        return "", tr("l'indirizzo non deve contenere nome e password")
    if "." not in host or host.startswith(".") or host.endswith(".") or ".." in host:
        return "", tr("manca il nome del sito")
    del port
    return u, ""


def pulisci(voce):
    """Una voce dell'elenco -> (voce pulita, "") o (None, motivo)."""
    if not isinstance(voce, dict):
        return None, tr("non è una voce")
    nome = voce.get("name")
    if not isinstance(nome, str) or not nome.strip():
        return None, tr("manca il nome")
    nome = " ".join(nome.split())
    if len(nome) > MAX_NOME:
        return None, tr("nome troppo lungo")
    url, why = controlla_url(voce.get("url"))
    if not url:
        return None, why
    gruppo = voce.get("group", "")
    if not isinstance(gruppo, str):
        return None, tr("gruppo non valido")
    gruppo = " ".join(gruppo.split())[:MAX_GRUPPO]
    return {"name": nome, "url": url, "group": gruppo}, ""


def leggi(qs):
    """L'elenco salvato nelle impostazioni (voci rovinate saltate in silenzio: le scrive solo il programma)."""
    try:
        data = json.loads(str(qs.value(CHIAVE, "[]") or "[]"))
    except (ValueError, TypeError):
        return []
    out = []
    for v in data if isinstance(data, list) else []:
        p, _ = pulisci(v)
        if p is not None and len(out) < MAX_SITI:
            out.append(p)
    return out


def salva(qs, siti):
    puliti = [p for p in (pulisci(v)[0] for v in siti) if p is not None][:MAX_SITI]
    qs.setValue(CHIAVE, json.dumps(puliti, ensure_ascii=False))
    return puliti


def esporta_testo(siti):
    data = {"type": FILE_TYPE, "version": FILE_VERSION,
            "sites": [p for p in (pulisci(v)[0] for v in siti) if p is not None][:MAX_SITI]}
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def importa(raw, esistenti):
    """Contenuto di un file .flcsiti e voci già presenti -> {"error", "added", "discarded": [(nome, motivo)],
    "doppi": quante c'erano già (stesso indirizzo), "over": quante non entrano}. Non salva niente."""
    out = {"error": None, "added": [], "discarded": [], "doppi": 0, "over": 0}
    bad = tr("Il file è rovinato o non è un elenco di siti di FreeLaserCut.")
    if isinstance(raw, (bytes, bytearray)):
        if len(raw) > MAX_FILE:
            out["error"] = tr("Il file è troppo grande per essere un elenco di siti.")
            return out
        try:
            raw = bytes(raw).decode("utf-8-sig")
        except UnicodeDecodeError:
            out["error"] = bad
            return out
    try:
        data = json.loads(str(raw or ""))
    except (ValueError, RecursionError):
        out["error"] = bad
        return out
    if not isinstance(data, dict) or data.get("type") != FILE_TYPE or not isinstance(data.get("sites"), list):
        out["error"] = bad
        return out
    v = data.get("version")
    if isinstance(v, bool) or not isinstance(v, int) or v < 1:
        out["error"] = bad
        return out
    if v > FILE_VERSION:
        out["error"] = tr("L'elenco è stato fatto con una versione più nuova di FreeLaserCut: aggiorna il programma e "
                          "riprova.")
        return out
    have = {s["url"].casefold() for s in esistenti}
    posto = MAX_SITI - len(esistenti)
    for voce in data["sites"]:
        p, why = pulisci(voce)
        if p is None:
            nome = voce.get("name") if isinstance(voce, dict) and isinstance(voce.get("name"), str) else "?"
            out["discarded"].append((nome[:MAX_NOME] or "?", why))
            continue
        if p["url"].casefold() in have:
            out["doppi"] += 1
            continue
        if len(out["added"]) >= posto:
            out["over"] += 1
            continue
        have.add(p["url"].casefold())
        out["added"].append(p)
    return out


def gruppi(siti):
    """[(gruppo, [siti])] nell'ordine in cui compaiono; il gruppo vuoto per primo."""
    out = {}
    for s in siti:
        out.setdefault(s.get("group", ""), []).append(s)
    return sorted(out.items(), key=lambda kv: (kv[0] != "", list(out).index(kv[0])))


# ======================================================================= sorveglianza dei download
def importabile(nome):
    n = nome.lower()
    return n.endswith(IMPORTABILI) and not n.endswith(A_META) and not n.startswith((".", "~$"))


class Sorveglia:
    """Guarda una cartella per un tempo limitato e dice quali file nuovi, completi e importabili sono comparsi.
    Senza Qt: chi la usa chiama passo() a intervalli (un timer). orologio e elenca si possono sostituire (prove)."""

    def __init__(self, cartella, minuti=MINUTI, orologio=time.time, elenca=None):
        self.cartella = cartella
        self.inizio = orologio()
        self.fine = self.inizio + minuti * 60.0
        self.orologio = orologio
        self.elenca = elenca or self._elenca
        self.misure = {}  # nome -> (dimensione, mtime) al passo prima: un file è finito se è fermo per un passo
        self.proposti = set()
        self.attiva = True
        self.errore = ""
        try:
            self.prima = set(self.elenca().keys())  # quello che c'era già al clic non si propone mai
        except OSError as exc:
            self.prima, self.attiva, self.errore = set(), False, str(exc)

    def _elenca(self):
        out = {}
        with os.scandir(self.cartella) as it:
            for e in it:
                try:
                    if e.is_file():
                        st = e.stat()
                        out[e.name] = (st.st_size, st.st_mtime)
                except OSError:
                    continue
        return out

    def passo(self):
        """-> elenco dei percorsi pronti da proporre (ognuno una volta sola). Dopo il tempo previsto smette."""
        if not self.attiva:
            return []
        if self.orologio() > self.fine:
            self.attiva = False
            return []
        try:
            ora = self.elenca()
        except OSError as exc:
            self.attiva, self.errore = False, str(exc)
            return []
        pronti = []
        for nome, (size, mtime) in ora.items():
            if nome in self.prima or nome in self.proposti or not importabile(nome):
                continue
            if mtime < self.inizio - 2.0:  # file vecchio (copiato o ripristinato con la sua data): non è un download
                continue
            prima = self.misure.get(nome)
            self.misure[nome] = (size, mtime)
            if size > 0 and prima == (size, mtime):
                pronti.append(os.path.join(self.cartella, nome))
                self.proposti.add(nome)
        return pronti

    def ferma(self):
        self.attiva = False


def cartella_download(qs=None):
    """La cartella scelta nella finestra «I miei siti», altrimenti quella dei download del sistema."""
    scelta = str(qs.value(CHIAVE_CARTELLA, "") or "") if qs is not None else ""
    if scelta and os.path.isdir(scelta):
        return scelta
    try:
        from PySide6.QtCore import QStandardPaths

        p = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
        if p:
            return p
    except Exception:  # noqa: BLE001
        pass
    return os.path.join(os.path.expanduser("~"), "Downloads")
