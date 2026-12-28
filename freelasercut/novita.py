# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Novità delle versioni (0.23.12, chiesta da Ale il 5/12/2026): l'elenco breve di che cosa è cambiato, versione per
versione, letto dal CHANGELOG. Questo modulo è il lettore: niente Qt, niente rete, niente scritture.

Fonte unica: `CHANGELOG.md`, lo stesso file che accompagna il programma (nessun secondo elenco da tenere allineato).
Il file si legge solo quando si apre la finestra, mai all'avvio.

Forma del file (è diventata un'interfaccia: le regole sono nell'elenco di chiusura delle versioni)
- versione:  `## X.Y.Z — g/m/aaaa`   (le più vecchie anche `## X.Y`, senza data, o con un nome fra «»)
- voce:      `- **Titolo.** (credito) testo…`, con eventuali righe rientrate sotto
- nelle versioni scritte a paragrafi una voce è un paragrafo che comincia in prima colonna; i trattini che lo
  seguono senza una riga vuota in mezzo sono suoi
- le voci vecchie senza grassetto si mostrano con la prima frase: mai scartate
Credito: la parentesi subito dopo il titolo, solo se comincia con una formula dell'elenco chiuso FORMULE (esistono
parentesi che non sono crediti: «(intervallo zero, velocità zero…)»).
Sicurezza: titolo che comincia con «Sicurezza:».
In evidenza (0.23.19): titolo che comincia con «★» (`- **★ Titolo.** …`): la funzione principale della versione. La
stella resta nelle note della Release (le legge anche la finestra dell'aggiornamento delle versioni vecchie); la
finestra Novità la toglie dal titolo e mette la voce in risalto, già aperta.

Invarianti: `leggi` e `carica` non sollevano mai eccezioni; un file mancante, vuoto, rovinato, enorme o con byte non
validi dà un elenco vuoto o parziale e un motivo, mai un errore all'utente.
"""
import datetime
import os
import re
from dataclasses import dataclass, field

TETTO_BYTE = 8 * 1024 * 1024  # oltre, il file non è il nostro (oggi 0,3 MB): si legge solo l'inizio
TITOLO_MAX = 90
STELLA = "★"  # davanti al titolo: voce in evidenza
INTESTAZIONE = "# Novità di FreeLaserCut"
# formule dei crediti (minuscole): come è scritto nel file -> frase del programma, tradotta, con {0} = chi
FORMULE = (
    ("segnalato da ", "segnalato da {0}"), ("segnalata da ", "segnalato da {0}"),
    ("segnalazione di ", "segnalato da {0}"),
    ("chiesto da ", "chiesto da {0}"), ("chiesta da ", "chiesto da {0}"),
    ("richiesta di ", "chiesto da {0}"), ("richiesto da ", "chiesto da {0}"),
    ("rapporto di ", "rapporto di {0}"), ("rapporti di ", "rapporti di {0}"),
    ("rapporto da ", "rapporto da {0}"), ("rapporti da ", "rapporti da {0}"),
    ("un'idea di ", "idea di {0}"), ("idea di ", "idea di {0}"), ("suggerimento di ", "idea di {0}"),
    ("prova di ", "prova di {0}"), ("grazie a ", "grazie a {0}"), ("traduzione di ", "traduzione di {0}"),
    ("domanda di ", "chiesto da {0}"), ("richieste di ", "chiesto da {0}"), ("contributo di ", "contributo di {0}"),
)
_VERSIONE = re.compile(r"^##\s+(\d+)\.(\d+)(?:\.(\d+))?\b(.*)$")
_DATA = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})\s*$")
_FRASE = re.compile(r"(?<=[.!?…])\s+(?=[A-ZÀ-Ý«*\[(])")

_SALUTO = re.compile(r"^(buon natale|buone feste|buon anno|buona pasqua)\b", re.I)


@dataclass
class Voce:
    titolo: str  # il titolo com'è scritto, senza il punto o i due punti finali
    mostrato: str  # la riga dell'elenco (titolo; se ha una o due parole, titolo più la prima frase)
    testo: str  # la voce intera in Markdown, per il dettaglio
    credito: tuple = None  # (frase con {0}, chi) oppure None
    ha_titolo: bool = True  # False: voce senza grassetto, il titolo è la prima frase
    sicurezza: bool = False
    evidenza: bool = False  # «★» davanti al titolo: la funzione principale della versione

    def saluto(self):
        """0.25.1: un augurio in cima alla versione («Buon Natale da FreeLaserCut!»), non una novità."""
        return bool(_SALUTO.match(self.titolo))

    def credito_it(self):
        return self.credito[0].format(self.credito[1]) if self.credito else ""


@dataclass
class Versione:
    numero: tuple  # (0, 23, 11)
    nome: str  # «0.23.11»
    data: object = None  # datetime.date oppure None (non scritta o scritta male)
    voci: list = field(default_factory=list)

    def ha_sicurezza(self):
        return any(v.sicurezza for v in self.voci)


def numero(testo):
    """«0.23.11», «v0.23.11», «0.23.11-pre» -> (0, 23, 11); None se non è un numero di versione."""
    m = re.match(r"^\s*v?(\d+)\.(\d+)(?:\.(\d+))?", str(testo or ""))
    if not m:
        return None
    n = tuple(int(x or 0) for x in m.groups())
    return n if all(x < 100000 for x in n) else None


def _accorcia(s, tetto=TITOLO_MAX):
    s = " ".join(s.split())
    return s if len(s) <= tetto else s[:tetto - 1].rstrip(" ,;:") + "…"


def _senza_markdown(s):
    """Per i titoli: via grassetti, corsivi, codice e collegamenti (resta il testo del collegamento)."""
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"(\*\*|__|`)", "", s)
    return re.sub(r"(?<!\w)\*(?!\s)([^*]+?)\*(?!\w)", r"\1", s)


def _prima_frase(s):
    s = " ".join(s.split())
    return _FRASE.split(s, 1)[0] if s else ""


def _voce(righe):
    """righe: le righe della voce (la prima senza il trattino). -> Voce"""
    testo = "\n".join(righe).strip()
    capo = righe[0].strip()
    titolo, resto, ha_titolo, con_punteggiatura = "", capo, False, ""
    if capo.startswith("**"):
        fine = capo.find("**", 2)
        if fine > 2:
            con_punteggiatura = capo[2:fine].strip()
            titolo = con_punteggiatura.rstrip(".:").strip()
            resto = capo[fine + 2:]
            ha_titolo = bool(titolo)
    credito, dopo_credito = None, ""
    r = resto.lstrip()
    if ha_titolo and r.startswith("("):
        chiusa, livello = -1, 0
        for i, c in enumerate(r):
            livello += (c == "(") - (c == ")")
            if livello == 0:
                chiusa = i
                break
        if chiusa > 1:
            dentro = " ".join(r[1:chiusa].split())
            basso = dentro.lower()
            for come, frase in FORMULE:
                if basso.startswith(come) and len(dentro) > len(come):
                    credito = (frase, _senza_markdown(dentro[len(come):]).strip())
                    dopo_credito = r[chiusa + 1:].strip()[:1]
                    resto = r[chiusa + 1:].lstrip(" .:")
                    break
    segno = credito and dopo_credito or resto.strip()[:1]  # «**Tedesco**: …», «**Ortur R2** (rapporti di Jens). …»
    segno = segno if segno in (".", ":") and con_punteggiatura[-1:] not in (".", ":") else ""
    corpo = _senza_markdown(resto.strip().lstrip(".:").strip())
    if not ha_titolo:
        tutto = _senza_markdown(capo)
        titolo = _accorcia(_prima_frase(tutto) or tutto)
        mostrato = titolo
    else:
        titolo = _senza_markdown(titolo)
        mostrato = titolo
        if len(titolo.split()) <= 2:  # «Lucio», «Catalogo:»: da soli non dicono niente
            frase = _prima_frase(corpo)
            if frase:
                mostrato = _accorcia(_senza_markdown(con_punteggiatura) + segno + " " + frase)
    evidenza = ha_titolo and titolo.startswith(STELLA)
    if evidenza:
        titolo = titolo[len(STELLA):].strip()
        mostrato = mostrato[len(STELLA):].strip()
    sicurezza = titolo.lower().startswith("sicurezza:")
    return Voce(titolo=_accorcia(titolo, 200), mostrato=_accorcia(mostrato), testo=testo, credito=credito,
                ha_titolo=ha_titolo, sicurezza=sicurezza, evidenza=evidenza)


def _voci(righe):
    """Le voci di una versione dalle sue righe (vedi «Forma del file»)."""
    voci, aperta, tipo, vuota_prima = [], None, None, True
    for riga in righe:
        if not riga.strip():
            vuota_prima = True
            continue
        rientrata = riga[:1] in (" ", "\t")
        trattino = riga.startswith(("- ", "* "))
        nuova = False
        if rientrata:
            nuova = aperta is None
        elif trattino:
            nuova = not (tipo == "paragrafo" and not vuota_prima) or aperta is None
        else:  # testo in prima colonna
            nuova = vuota_prima or aperta is None
        if nuova:
            if aperta:
                voci.append(_voce(aperta))
            aperta = [riga[2:] if trattino else riga.lstrip()]
            tipo = "trattino" if trattino else "paragrafo"
        else:
            aperta.append(riga)
        vuota_prima = False
    if aperta:
        voci.append(_voce(aperta))
    return [v for v in voci if v.titolo or v.testo]


def leggi(testo):
    """Il testo del CHANGELOG -> [Versione] dalla più recente. Non solleva eccezioni."""
    try:
        return _leggi(testo)
    except Exception:  # noqa: BLE001 — un file scritto in modo inatteso non deve dare un errore a chi guarda le novità
        return []


def _leggi(testo):
    if not isinstance(testo, str):
        return []
    testo = testo.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    versioni, per_numero, corrente, righe = [], {}, None, []

    def chiudi():
        if corrente is not None:
            corrente.voci.extend(_voci(righe))

    for riga in testo.split("\n"):
        if riga.startswith("## ") or riga.startswith("##\t"):
            chiudi()
            righe = []
            m = _VERSIONE.match(riga)
            if not m:
                corrente = None  # un titolo che non è una versione: quello che segue non è di nessuno
                continue
            num = (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))
            if num in per_numero:  # due volte lo stesso numero: le voci vanno insieme
                corrente = per_numero[num]
                continue
            data, d = None, _DATA.search(m.group(4) or "")
            if d:
                try:
                    data = datetime.date(int(d.group(3)), int(d.group(2)), int(d.group(1)))
                except ValueError:
                    data = None
            nome = ".".join(x for x in (m.group(1), m.group(2), m.group(3)) if x is not None)
            corrente = per_numero[num] = Versione(num, nome, data)
            versioni.append(corrente)
        elif riga.startswith("# "):
            chiudi()
            righe, corrente = [], None
        elif corrente is not None:
            righe.append(riga)
    chiudi()
    versioni.sort(key=lambda v: v.numero, reverse=True)
    return versioni


def trova_file(da=None):
    """Il CHANGELOG che accompagna il programma, nei quattro posti in cui può stare: accanto al pacchetto (sorgente),
    una cartella sopra (Windows e Store: programma in `app\\freelasercut`), `share/doc/freelasercut` (AppImage:
    programma in `usr/app/freelasercut`), `Contents/Resources` (Mac: programma fra le librerie). Si accetta solo un
    file che comincia come il nostro. -> percorso o None"""
    try:
        qui = os.path.abspath(da or os.path.dirname(__file__))
        visti = set()
        for _ in range(9):
            su = os.path.dirname(qui)
            for p in (os.path.join(su, "CHANGELOG.md"), os.path.join(su, "share", "doc", "freelasercut", "CHANGELOG.md"),
                      os.path.join(su, "Resources", "CHANGELOG.md")):
                if p not in visti and os.path.isfile(p):
                    visti.add(p)
                    with open(p, "rb") as fh:
                        capo = fh.read(200).decode("utf-8", "replace").lstrip("﻿").lstrip()
                    if capo.startswith(INTESTAZIONE):
                        return p
            if su == qui:
                break
            qui = su
    except OSError:
        pass
    return None


def carica(percorso=None):
    """-> ([Versione], motivo): motivo è "" se va tutto bene, altrimenti «manca», «vuoto» o «illeggibile»."""
    try:
        p = percorso or trova_file()
        if not p or not os.path.isfile(p):
            return [], "manca"
        with open(p, "rb") as fh:
            dati = fh.read(TETTO_BYTE + 1)
        if len(dati) > TETTO_BYTE:  # si tiene l'inizio, fino all'ultima riga intera
            dati = dati[:TETTO_BYTE]
            dati = dati[:dati.rfind(b"\n") + 1]
        versioni = leggi(dati.decode("utf-8", "replace"))
        return versioni, "" if versioni else "vuoto"
    except Exception:  # noqa: BLE001
        return [], "illeggibile"


# ---------------------------------------------------------------------- che cosa mostrare
def nuove_per(versioni, ultima_vista, attuale):
    """Le versioni «nuove per te»: più nuove dell'ultima di cui la persona ha avuto le novità e non oltre quella
    installata. ultima_vista None = non si sa (prima volta): nessuna."""
    if not ultima_vista or not attuale or tuple(ultima_vista) >= tuple(attuale):
        return []
    return [v for v in versioni if tuple(ultima_vista) < v.numero <= tuple(attuale)]


def principali(versione):
    """«Solo le principali»: le prime due voci della versione più quelle in evidenza e di sicurezza, nell'ordine del
    file. 0.25.1: un augurio in cima si mostra ma non prende il posto di una novità."""
    prime = [v for v in versione.voci if not v.saluto()][:2]
    return [v for v in versione.voci if v.saluto() or v in prime or v.sicurezza or v.evidenza]


def senza_accenti(s):
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFKD", str(s).casefold()) if not unicodedata.combining(c))


def cerca(versioni, parole, tradotto=None):
    """Le voci che contengono tutte le parole (senza badare a maiuscole e accenti) nel titolo mostrato, nel credito,
    nel testo italiano o nel titolo tradotto. -> [(Versione, [Voce])] solo con le versioni che ne hanno."""
    chiavi = [k for k in senza_accenti(parole).split() if k]
    if not chiavi:
        return [(v, list(v.voci)) for v in versioni]
    out = []
    for v in versioni:
        trovate = []
        for voce in v.voci:
            fieno = senza_accenti(" ".join((v.nome, voce.mostrato, voce.credito_it(), voce.testo,
                                            tradotto(voce) if tradotto else "")))
            if all(k in fieno for k in chiavi):
                trovate.append(voce)
        if trovate:
            out.append((v, trovate))
    return out


# ---------------------------------------------------------------------- titoli nelle altre lingue
# Il CHANGELOG è in italiano. I titoli delle voci sono tradotti in cataloghi a parte
# (`locale/novita/<lingua>.json`: riga mostrata in italiano -> traduzione), letti solo quando si apre la finestra:
# i cataloghi del programma non crescono a ogni versione. La spiegazione completa resta in italiano.
CATALOGHI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "locale", "novita")
_titoli = {}


def titoli(lingua):
    """Il catalogo dei titoli di una lingua ({} se non c'è o non si legge)."""
    if lingua not in _titoli:
        import json

        try:
            with open(os.path.join(CATALOGHI, f"{lingua}.json"), encoding="utf-8") as fh:
                dati = json.load(fh)
            _titoli[lingua] = {str(k): str(v) for k, v in dati.items() if v} if isinstance(dati, dict) else {}
        except (OSError, ValueError):
            _titoli[lingua] = {}
    return _titoli[lingua]


def titolo_in(voce, lingua):
    """La riga dell'elenco nella lingua chiesta; se manca: inglese, poi italiano (come il resto del programma)."""
    if lingua == "it":
        return voce.mostrato
    return titoli(lingua).get(voce.mostrato) or titoli("en").get(voce.mostrato) or voce.mostrato


# ---------------------------------------------------------------------- segno «nuova per te» e striscia
# Tre impostazioni (lette con tipo e limiti da chi chiama, qui arrivano già come terne o None):
#   vista  = fino a quale versione la persona ha avuto le novità (si aggiorna quando apre la finestra)
#   ultima = la versione del programma all'avvio precedente (per accorgersi di un aggiornamento)
#   note   = la versione di cui la finestra «Aggiornamento disponibile» ha mostrato le note
CHIAVE_VISTA, CHIAVE_ULTIMA, CHIAVE_NOTE = "novita_vista", "novita_ultima", "novita_note"


def _prima_di(n):
    """Un numero subito sotto la versione n (serve a dire «nuova per te è solo questa»)."""
    return (n[0], n[1], n[2] - 1) if n[2] > 0 else (n[0], n[1] - 1, 99999) if n[1] > 0 else (max(0, n[0] - 1), 99999, 99999)


def all_avvio(attuale, vista, ultima, note, prima_installazione):
    """Che cosa fare all'avvio, confrontando solo numeri di versione (il file non si legge).
    -> (vista da salvare, ultima da salvare, aggiornamento): aggiornamento è None oppure (da, dal_programma) quando
    il programma è appena stato aggiornato dalla versione `da`; dal_programma dice se le note della versione nuova
    erano già state mostrate dalla finestra dell'aggiornamento."""
    if not attuale:
        return vista, ultima, None
    attuale = tuple(attuale)
    if prima_installazione and not ultima and not vista:  # niente da raccontare a chi ha appena installato
        return attuale, attuale, None
    if not ultima:  # arriva da prima della 0.23.12: nuova per lui è solo questa, e non si sa quante ne ha saltate
        return (tuple(vista) if vista and tuple(vista) <= attuale else _prima_di(attuale)), attuale, None
    ultima = tuple(ultima)
    if vista is None or tuple(vista) > attuale:
        vista = min(ultima, attuale)
    vista = tuple(vista)
    if ultima > attuale:  # è tornato a una versione più vecchia
        return attuale, attuale, None
    if ultima == attuale:
        return vista, attuale, None
    return vista, attuale, (ultima, bool(note) and tuple(note) == attuale)


def striscia(versioni, da, attuale, dal_programma):
    """Dopo un aggiornamento: serve la striscia «FreeLaserCut aggiornato alla …»? Solo se le versioni saltate sono
    due o più, oppure se l'aggiornamento non è passato dalla finestra del programma (che le note le ha già mostrate).
    versioni: quelle lette dal file ([] se il file non c'è: allora non si sa quante sono).
    -> None oppure (quante versioni o None, ci sono correzioni di sicurezza)"""
    if not attuale or not da or tuple(da) >= tuple(attuale):
        return None
    nuove = [v for v in versioni if tuple(da) < v.numero <= tuple(attuale)]
    n = len(nuove) if versioni else None
    if (n is not None and n >= 2) or not dal_programma:
        return n, any(v.ha_sicurezza() for v in nuove)
    return None
