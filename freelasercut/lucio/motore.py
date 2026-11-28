# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Lucio, il motore (0.23.6, in prova). Nessuna parte di questo modulo usa Qt.

Lucio non inventa: sceglie fra risposte già scritte. Due archivi:
- A, le schede scritte a mano (schede_it.SCHEDE);
- B, una scheda per ogni comando e voce della guida, costruita dal programma vero (percorso nel menu, scorciatoia,
  testo della guida) più le domande di chi non sa il nome del comando (schede_it.DOMANDE_COMANDI).
La domanda si confronta con i «modi di chiedere» di ogni scheda: parole ridotte alla radice e pezzetti di 3–5 lettere
(reggono gli errori di battitura), pesati per quanto sono rari (TF-IDF), somiglianza del coseno. Solo numpy.
Tre esiti: «risposta» (sicura), «chiedi» (Forse cerchi: A / B / C), «non_so». Mai una risposta a caso.
"""
import difflib
import re
import unicodedata
import zlib

import numpy as np

from . import schede_it

SOGLIA, SICURA, SICURA_CMD, QUASI_NOME, VICINO = 0.30, 0.45, 0.50, 0.80, 0.90
COPERTURA = 0.45  # sotto: la domanda ha troppe parole che la scheda non conosce → al massimo «Forse cerchi»
_SPLIT = re.compile(r"\?|;|\. |\binoltre\b|\bpoi\b|\banche\b(?= come)| e (?=(?:come|mettere|poi|anche|si può|perché|dove))")
# parole che rimandano alla domanda di prima («farla incidere lo stesso», «e per il cuoio?»)
_SEGUITO = re.compile(r"\b(lo stesso|la stessa|stesso|farl[aoie]|questo|questa|quello|quella|anche|invece|ancora|"
                      r"allora|e se|e per|e con|e invece|e come|e dove)\b|^e\b", re.I)
_SUFFISSI = ("azione", "azioni", "mente", "ando", "endo", "are", "ere", "ire", "ato", "ata", "ati", "ate", "uto", "uta",
             "ito", "ita", "ino", "ina", "i", "e", "a", "o")
_VUOTE = set(schede_it.PAROLE_VUOTE)


def _norm(s):
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]+", " ", s)


def _radice(w):
    for suf in _SUFFISSI:
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def parole(s):
    out = []
    for w in _norm(s).split():
        w = re.sub(r"(.)\1{2,}", r"\1", w)  # «joystickkkk», «serveeeee»
        for x in schede_it.SINONIMI.get(w, w).split():
            if x and x not in _VUOTE and len(x) > 1:
                out.append("w:" + _radice(x))
    return out


def _tratti(s):
    t = " " + " ".join(re.sub(r"(.)\1{2,}", r"\1", w) for w in _norm(s).split() if w not in _VUOTE) + " "
    return parole(s) * 2 + ["c:" + t[i:i + n] for n in (3, 4, 5) for i in range(len(t) - n + 1)]


class Indice:
    """Le schede e i loro modi di chiedere, pronti per il confronto."""

    def __init__(self, schede):
        self.schede = schede
        righe = [(i, q) for i, s in enumerate(schede) for q in list(s["domande"]) + [s["titolo"]]]
        docs = [_tratti(q) for _, q in righe]
        conta = {}
        for d in docs:
            for t in set(d):
                conta[t] = conta.get(t, 0) + 1
        self.voc = {t: k for k, t in enumerate(conta)}
        n = len(docs)
        self.idf = np.array([np.log((1 + n) / (1 + c)) + 1 for c in conta.values()], dtype=np.float32)
        self.M = np.vstack([self._vec(d) for d in docs]) if docs else np.zeros((0, len(self.voc)), dtype=np.float32)
        self.chi = np.array([i for i, _ in righe], dtype=np.int64)
        # le parole di ogni scheda (domande, titolo e risposta): servono a capire se la domanda parla d'altro
        self.radici = [set(parole(" ".join(list(s["domande"]) + [s["titolo"], s["risposta"]]))) for s in schede]

    def copertura(self, testo, indici):
        """Quanta parte delle parole della domanda si ritrova nelle schede scelte (0–1). «Come si incide sulla luna?»
        somiglia a «Incidi», ma «luna» non c'è da nessuna parte: copertura bassa, niente risposta sicura."""
        ws = set(parole(testo))
        if len(ws) < 2:
            return 1.0
        voc = set().union(*[self.radici[i] for i in indici]) if indici else set()
        lunghe = [v[2:] for v in voc if len(v) >= 6]
        ok = 0
        for w in ws:
            if w in voc or (len(w) >= 7 and difflib.get_close_matches(w[2:], lunghe, n=1, cutoff=0.8)):
                ok += 1
        return ok / len(ws)

    def _vec(self, tratti):
        v = np.zeros(len(self.voc), dtype=np.float32)
        for t in tratti:
            k = self.voc.get(t)
            if k is not None:
                v[k] += 1
        v = np.log1p(v) * self.idf
        n = float(np.linalg.norm(v))
        return v / n if n else v

    def punteggi(self, testo):
        best = np.zeros(len(self.schede), dtype=np.float32)
        if len(self.chi):
            np.maximum.at(best, self.chi, self.M @ self._vec(_tratti(testo)))
        return best

    def rispondi(self, testo):
        """-> ("risposta", [indici]) | ("chiedi", [indici]) | ("non_so", []) guardando solo questo archivio."""
        trovati = []
        for p in [p for p in _SPLIT.split(testo) if p and len(parole(p)) >= 2] or [testo]:
            sc = self.punteggi(p)
            o = int(np.argmax(sc)) if len(sc) else -1
            if o >= 0 and sc[o] >= SICURA and o not in trovati:
                trovati.append(o)
        if len(trovati) >= 2:  # domanda doppia: «come spengo un livello e metto il taglio per ultimo?»
            return "risposta", trovati[:2]
        sc = self.punteggi(testo)
        if not len(sc):
            return "non_so", []
        o = np.argsort(-sc)
        if sc[o[0]] < SOGLIA:
            return "non_so", []
        if (len(o) > 1 and sc[o[1]] >= VICINO * sc[o[0]]) or sc[o[0]] < SICURA:
            return "chiedi", [int(k) for k in o[:3] if sc[k] >= SOGLIA * 0.9]
        return "risposta", [int(o[0])]


def schede_comandi(catalogo):
    """catalogo: [{chiave, titolo, dove, tasti, testo}] letto dal programma (lucio_ui.catalogo). -> schede dell'archivio B."""
    out = []
    for c in catalogo:
        et = c["titolo"].rstrip("…").strip()
        if not et:
            continue
        dove = c.get("dove") or ""
        if dove and c.get("tasti"):
            dove += " (tasto {0})".format(c["tasti"])
        risposta = ("Dove: {0}. ".format(dove) if dove else "") + (c.get("testo") or "")
        if not risposta.strip():
            continue
        out.append(dict(id="cmd:" + c["chiave"], titolo=et, risposta=risposta.strip(), refs=[], mostra=c["chiave"],
                        domande=list(schede_it.DOMANDE_COMANDI.get(c["chiave"], []))
                        + [et, "dove trovo " + et, "come si usa " + et, "a cosa serve " + et]))
    return out


class Lucio:
    """Le due raccolte insieme, più le domande di seguito. rispondi() -> (esito, [schede])."""

    def __init__(self, catalogo=()):
        self.a = Indice(schede_it.SCHEDE)
        self.b = Indice(schede_comandi(catalogo))
        self.prima = None
        self._voc = None

    def scheda(self, ident):
        for s in self.a.schede + self.b.schede:
            if s["id"] == ident:
                return s
        return None

    def _scegli(self, q):
        ta, ia = self.a.rispondi(q)
        pa, pb = self.a.punteggi(q), self.b.punteggi(q)
        top_a = float(pa.max()) if len(pa) else 0.0
        ob = np.argsort(-pb)
        b0 = float(pb[ob[0]]) if len(ob) else 0.0
        b1 = float(pb[ob[1]]) if len(ob) > 1 else 0.0
        solo_b = b0 > top_a and b1 < VICINO * b0
        if b0 >= QUASI_NOME and solo_b:  # chiesto il comando quasi con il suo nome
            return "risposta", [self.b.schede[ob[0]]]
        if ta == "risposta" and top_a >= b0 * 0.95:
            return ta, [self.a.schede[i] for i in ia]
        if b0 >= SICURA_CMD and solo_b:
            return "risposta", [self.b.schede[ob[0]]]
        if ta == "risposta":
            return ta, [self.a.schede[i] for i in ia]
        prop = self._proposte(q)
        return ("chiedi", prop) if prop else ("non_so", [])

    def _proposte(self, q, prime=()):
        pa, pb = self.a.punteggi(q), self.b.punteggi(q)
        prop = [(float(pa[i]), self.a.schede[i]) for i in np.argsort(-pa)[:3]] + \
               [(float(pb[i]), self.b.schede[i]) for i in np.argsort(-pb)[:3]]
        out = list(prime)
        for p, s in sorted(prop, key=lambda x: -x[0]):
            if p >= SOGLIA and not any(s is x for x in out):
                out.append(s)
        return out[:3]

    def _sconosciute(self, q):
        """Le parole della domanda che non compaiono in nessuna scheda, nemmeno con un errore di battitura."""
        if self._voc is None:
            self._voc = set().union(*self.a.radici, *self.b.radici)
            self._voc_lunghe = [v[2:] for v in self._voc if len(v) >= 6]
        return [w for w in set(parole(q)) if len(w) >= 6 and w not in self._voc
                and not difflib.get_close_matches(w[2:], self._voc_lunghe, n=1, cutoff=0.8)]

    def _coperta(self, q, schede):
        for ind in (self.a, self.b):
            idx = [i for i, s in enumerate(ind.schede) if any(s is x for x in schede)]
            if idx and len(idx) == len(schede):
                return ind.copertura(q, idx)
        return 1.0

    def _uno(self, q):
        esito, schede = self._scegli(q)
        if esito == "risposta":
            # due freni contro la risposta sicura ma sbagliata: troppe parole che la scheda non conosce, oppure una
            # domanda corta con una parola che non c'è in tutto l'archivio («come si incide sulla luna?»)
            corta = len(set(parole(q))) <= 4
            if self._coperta(q, schede) < COPERTURA or (corta and self._sconosciute(q)):
                return "chiedi", self._proposte(q, schede)
        return esito, schede

    def rispondi(self, q):
        q = (q or "").strip()
        if not q:
            return "non_so", []
        esito, schede = self._uno(q)
        if esito != "risposta" and self.prima and len(parole(q)) <= 6 and _SEGUITO.search(q):
            e2, s2 = self._uno(self.prima + " " + q)
            if e2 == "risposta":
                esito, schede = e2, s2
        self.prima = q
        return esito, schede


# ---------------------------------------------------------------- tono: ironia all'inglese, mai contro la persona
_SFOGO = re.compile(r"\b(cazz\w*|minchi\w*|porc\w*|merd\w*|vaffa\w*|fanc\w*|stronz\w*|cavolo|ciufolo|accidenti|"
                    r"maledett\w*|diavolo)\b", re.I)
APERTURE_SFOGO = (
    "Respiro profondo. Il legno non scappa, e io nemmeno.",
    "Capisco la frustrazione: anch'io, a volte, vorrei spegnermi e riaccendermi.",
    "Mantengo un contegno britannico. Ecco cosa fare.",
    "Tranquillo, nessun laser è stato maltrattato nella stesura di questa risposta.",
    "Ho sentito il tono. Faccio finta di niente, da vero gentleman.",
    "Il punto esclamativo è arrivato forte e chiaro. Veniamo a noi.",
    "Facciamo così: tu ti prendi un tè, io ti risolvo il problema.",
)
APERTURE = ("", "", "", "Domanda eccellente, se posso permettermi.", "Semplice, una volta che lo sai.", "Ah, un classico.")
APERTURE_NON_SO = (
    "Qui devo alzare bandiera bianca: non ho una risposta sicura e preferisco non inventarla.",
    "Confesso: questa non la so. Meglio un «non lo so» onesto che un menu inventato.",
    "Il mio monocolo non arriva fin lì. Non lo so, e non tiro a indovinare.",
)
APERTURE_FORSE = ("Non sono sicuro di aver capito. Forse cerchi una di queste:",
                  "Ho qualche idea, ma preferisco chiedere. Intendevi:")


def sfogo(t):
    lettere = sum(c.isalpha() for c in t)
    return bool(_SFOGO.search(t) or re.search(r"[!?]{3,}", t) or re.search(r"([a-z])\1{3,}", t, re.I)
                or (lettere > 12 and sum(c.isupper() for c in t) > 0.6 * lettere))


def apertura(domanda, esito):
    """Una riga prima della risposta. Sempre la stessa per la stessa domanda (niente dadi: le prove la ritrovano)."""
    lista = {"non_so": APERTURE_NON_SO, "chiedi": APERTURE_FORSE}.get(esito) or \
        (APERTURE_SFOGO if sfogo(domanda) else APERTURE)
    return lista[zlib.crc32(domanda.encode("utf-8")) % len(lista)]


# ---------------------------------------------------------------- «guardo io»: lo stato del programma
def controlla(stato):
    """stato: {collegato, lavoro, livelli: [{nome, forme, incidi, potenza}], fuori_piano}. -> la prima causa trovata
    per cui «non incide», in parole semplici, oppure None."""
    if not stato.get("collegato"):
        return "il laser non è collegato. Scheda Laser → «Collega»."
    attivi = [liv for liv in stato.get("livelli", []) if liv["forme"] and liv["incidi"]]
    if not attivi:
        spenti = [liv["nome"] for liv in stato.get("livelli", []) if liv["forme"] and not liv["incidi"]]
        if spenti:
            return "le forme stanno su {0}, che ha «Incidi» spento. Rimetti la spunta nella tabella dei Livelli.".format(
                ", ".join(spenti))
        return "sul piano non c'è niente da incidere."
    zero = [liv["nome"] for liv in attivi if liv["potenza"] <= 0]
    if len(zero) == len(attivi):
        return "la potenza di {0} è a 0 %. Un laser molto zen, ma così non incide: alza la potenza.".format(", ".join(zero))
    if stato.get("fuori_piano"):
        return "ci sono forme fuori dal piano: spostale dentro, oppure usa «Solo gli oggetti selezionati»."
    return None


# ---------------------------------------------------------------- domanda anonima per chi sviluppa
_PULIZIA = (
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[email]"),
    (re.compile(r"https?://\S+|www\.\S+", re.I), "[indirizzo web]"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?\b"), "[indirizzo di rete]"),
    (re.compile(r"\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b", re.I), "[indirizzo di rete]"),
    (re.compile(r"[A-Za-z]:\\[^\s\"']*|(?:/(?:home|Users|mnt|media|tmp|var)/)[^\s\"']*"), "[percorso]"),
    (re.compile(r"\bCOM\d+\b|/dev/tty\w*", re.I), "[porta]"),
    (re.compile(r"(?<!\w)@\w{2,}"), "[nome utente]"),
    (re.compile(r"(?:\+|00)?\d[\d .-]{7,}\d"), "[numero]"),
    (re.compile(r"\b[A-Z0-9]{10,}\b"), "[codice]"),
)
MAX_DOMANDA = 500


def pulisci(testo):
    """Toglie quello che può dire chi sei: email, telefoni, percorsi, indirizzi, porte, nomi utente, codici lunghi."""
    for rx, sost in _PULIZIA:
        testo = rx.sub(sost, testo)
    return testo.strip()[:MAX_DOMANDA]


def pacchetto(domanda, versione, interfaccia, proposte=(), scelta="", utile=None):
    """Tutto quello che parte, e nient'altro: niente macchina, file, foto, progetti, nome del PC, porte."""
    return {"tipo": "domanda-assistente", "domanda": pulisci(domanda), "lingua": "it", "versione": versione,
            "interfaccia": interfaccia, "proposte": [str(p) for p in proposte][:3], "scelta": str(scelta or ""),
            "utile": utile}
