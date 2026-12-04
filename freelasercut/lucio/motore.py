# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Lucio, il motore (0.23.6, in prova). Nessuna parte di questo modulo usa Qt.

0.23.8: Lucio parla anche inglese. Ogni lingua è un archivio (schede_it, schede_en) con le sue risposte, i suoi modi
di chiedere, le parole vuote, i sinonimi, il modo di ridurre le parole alla radice e le frasi di contorno: la classe
Lingua li tiene insieme. Senza indicazione vale l'italiano, che resta identico a prima.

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
    s = unicodedata.normalize("NFKD", s.lower().replace("ß", "ss"))  # 0.23.9: il tedesco (Maße = masse)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]+", " ", s)


def _radice(w):
    for suf in _SUFFISSI:
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


class Lingua:
    """Tutto quello che cambia da una lingua all'altra. mod è l'archivio (schede_it, schede_en…): SCHEDE,
    DOMANDE_COMANDI, SINONIMI, PAROLE_VUOTE e, per le lingue diverse dall'italiano, radice(), SPLIT, SEGUITO, SFOGO,
    le APERTURE, MODELLI e FRASI (frase italiana del programma → frase nella lingua)."""

    def __init__(self, codice, mod, base=None):
        def v(nome, predefinito=None):
            if hasattr(mod, nome):
                return getattr(mod, nome)
            return getattr(base, nome.lower()) if base is not None else predefinito

        self.codice, self.mod = codice, mod
        self.schede, self.domande_comandi = mod.SCHEDE, mod.DOMANDE_COMANDI
        self.sinonimi, self.vuote = mod.SINONIMI, set(mod.PAROLE_VUOTE)
        self.radice = getattr(mod, "radice", None) or (base.radice if base is not None else _radice)
        self.split, self.seguito, self.sfogo = v("SPLIT"), v("SEGUITO"), v("SFOGO")
        self.aperture, self.aperture_sfogo = v("APERTURE"), v("APERTURE_SFOGO")
        self.aperture_non_so, self.aperture_forse = v("APERTURE_NON_SO"), v("APERTURE_FORSE")
        self.modelli = v("MODELLI")
        # 0.23.11: le battute sulle parolacce (per ora solo in italiano; senza, valgono le APERTURE_SFOGO)
        self.parolacce = [(n, re.compile(e, re.I), b) for n, e, b in (getattr(mod, "PAROLACCE", None) or ())]
        self.raccordi = getattr(mod, "RACCORDI", ("",))
        self.solo_parolaccia = getattr(mod, "SOLO_PAROLACCIA", "")
        self.frasi = getattr(mod, "FRASI", {})

    def f(self, testo):
        """La frase nella lingua (in italiano è lei stessa)."""
        return self.frasi.get(testo, testo)


def parole(s, L=None):
    L = L or IT
    out = []
    for w in _norm(s).split():
        w = re.sub(r"(.)\1{2,}", r"\1", w)  # «joystickkkk», «serveeeee»
        for x in L.sinonimi.get(w, w).split():
            if x and x not in L.vuote and len(x) > 1:
                out.append("w:" + L.radice(x))
    return out


def _tratti(s, L=None):
    L = L or IT
    t = " " + " ".join(re.sub(r"(.)\1{2,}", r"\1", w) for w in _norm(s).split() if w not in L.vuote) + " "
    return parole(s, L) * 2 + ["c:" + t[i:i + n] for n in (3, 4, 5) for i in range(len(t) - n + 1)]


class Indice:
    """Le schede e i loro modi di chiedere, pronti per il confronto."""

    def __init__(self, schede, L=None):
        self.schede = schede
        self.L = L = L or IT
        righe = [(i, q) for i, s in enumerate(schede) for q in list(s["domande"]) + [s["titolo"]]]
        docs = [_tratti(q, L) for _, q in righe]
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
        self.radici = [set(parole(" ".join(list(s["domande"]) + [s["titolo"], s["risposta"]]), L)) for s in schede]

    def copertura(self, testo, indici):
        """Quanta parte delle parole della domanda si ritrova nelle schede scelte (0–1). «Come si incide sulla luna?»
        somiglia a «Incidi», ma «luna» non c'è da nessuna parte: copertura bassa, niente risposta sicura."""
        ws = set(parole(testo, self.L))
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
            np.maximum.at(best, self.chi, self.M @ self._vec(_tratti(testo, self.L)))
        return best

    def rispondi(self, testo):
        """-> ("risposta", [indici]) | ("chiedi", [indici]) | ("non_so", []) guardando solo questo archivio."""
        trovati = []
        for p in [p for p in self.L.split.split(testo) if p and len(parole(p, self.L)) >= 2] or [testo]:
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


def schede_comandi(catalogo, L=None):
    """catalogo: [{chiave, titolo, dove, tasti, testo}] letto dal programma (lucio_ui.catalogo). -> schede dell'archivio B."""
    L = L or IT
    out = []
    for c in catalogo:
        et = c["titolo"].rstrip("…").strip()
        if not et:
            continue
        dove = c.get("dove") or ""
        if dove and c.get("tasti"):
            dove += L.f(" (tasto {0})").format(c["tasti"])
        risposta = (L.f("Dove: {0}. ").format(dove) if dove else "") + (c.get("testo") or "")
        if not risposta.strip():
            continue
        out.append(dict(id="cmd:" + c["chiave"], titolo=et, risposta=risposta.strip(), refs=[], mostra=c["chiave"],
                        domande=list(L.domande_comandi.get(c["chiave"], []))
                        + [et] + [m.format(et) for m in L.modelli]))
    return out


class Lucio:
    """Le due raccolte insieme, più le domande di seguito. rispondi() -> (esito, [schede])."""

    def __init__(self, catalogo=(), lingua="it"):
        self.L = L = _archivio(lingua)
        self.a = Indice(L.schede, L)
        self.b = Indice(schede_comandi(catalogo, L), L)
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
        return [w for w in set(parole(q, self.L)) if len(w) >= 6 and w not in self._voc
                and not difflib.get_close_matches(w[2:], self._voc_lunghe, n=1, cutoff=0.8)]

    def _coperta(self, q, schede):
        for ind in (self.a, self.b):
            idx = [i for i, s in enumerate(ind.schede) if any(s is x for x in schede)]
            if idx and len(idx) == len(schede):
                return ind.copertura(q, idx)
        return 1.0

    def _tutte_sconosciute(self, q):
        """Nessuna parola della domanda compare nell'archivio, nemmeno con un errore di battitura: parole a caso.
        (0.23.8: in inglese i pezzetti di parola somigliano più spesso a qualcosa: «frobnicate» ↔ «duplicate».)"""
        ws = set(parole(q, self.L))
        if not ws:
            return False
        self._sconosciute("")  # prepara il vocabolario
        return not any(w in self._voc or (len(w) >= 6 and difflib.get_close_matches(w[2:], self._voc_lunghe, n=1,
                                                                                   cutoff=0.8)) for w in ws)

    def _uno(self, q):
        if self._tutte_sconosciute(q):
            return "non_so", []
        esito, schede = self._scegli(q)
        if esito == "risposta":
            # due freni contro la risposta sicura ma sbagliata: troppe parole che la scheda non conosce, oppure una
            # domanda corta con una parola che non c'è in tutto l'archivio («come si incide sulla luna?»)
            corta = len(set(parole(q, self.L))) <= 4
            if self._coperta(q, schede) < COPERTURA or (corta and self._sconosciute(q)):
                return "chiedi", self._proposte(q, schede)
        return esito, schede

    def rispondi(self, q):
        q = senza_parolacce((q or "").strip(), self.L).strip()  # 0.23.11
        if not q:
            return "non_so", []
        esito, schede = self._uno(q)
        if esito != "risposta" and self.prima and len(parole(q, self.L)) <= 6 and self.L.seguito.search(q):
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

# 0.23.11 (idea di Ale): una battuta diversa per ogni parolaccia. Lucio ammonisce con garbo, ammette che le dice anche
# lui, ironia all'inglese e un filo di malizia; mai contro la persona e mai la parolaccia ripetuta tale e quale.
# Ogni gruppo: (nome, espressione, battute). Vince la parolaccia che compare per prima nella domanda; le bestemmie
# stanno prima di «porco/porca», che altrimenti le prenderebbe. Le battute sono solo la battuta: la frase che porta
# alla risposta (RACCORDI) o alle proposte e al «non lo so» la aggiunge apertura().
PAROLACCE = (
    ("bestemmia", r"\b(?:porc[oa]|dio|zio)\s+(?:dio|cane|porco|boia|bestia|maiale|ladro|madonna|cristo)\b|"
                  r"\bmadonna\s+(?:ladra|maiala|puttana|troia|porca)\b|\bcristo\b",
     ("Lasciamo stare i piani alti: io ho già il mio da fare con i piani di lavoro.",
      "Anch'io ogni tanto alzo gli occhi al cielo, ma senza nominare nessuno: ho già un monocolo a rischio.",
      "I santi non c'entrano: di solito la colpa è di un cavo.")),
    ("cazzo", r"\b(?:in)?cazz\w*",
     ("Ah, la parola più versatile della lingua italiana. La uso anch'io, ma solo quando la testa sbatte sul "
      "finecorsa.",
      "Linguaggio colorito, signore. La dico anch'io, eh: sottovoce e con l'accento di Oxford.",
      "È la stessa che dico io quando qualcuno prova a tagliare il PVC. Ma fra gentiluomini, risolviamo.",
      "La prendo come un modo affettuoso di chiamarmi. Ricambio a modo mio.")),
    ("minchia", r"\bminchi\w*",
     ("Nobile esclamazione di stupore. La dico anch'io davanti ai G-code da ottanta mega.",
      "La capisco: l'ho detta anch'io la prima volta che ho visto un riempimento a 0,01 mm.",
      "Esclamazione registrata, con tutto il rispetto per la Trinacria.")),
    ("merda", r"\bmerd\w*",
     ("A volte è proprio così, lo ammetto: la dico anch'io quando il compensato è pieno di colla.",
      "Messaggio ricevuto e, per igiene, già passato all'aspiratore.",
      "Parola da stalla, ma confesso che la uso anch'io nei giorni di fumo nero.")),
    ("vaffa", r"\bvaffa\w*|\ba?f+ancul\w*",
     ("Ci andrei volentieri, ma ho solo alette, niente gambe.",
      "Molto gentile. Anch'io ci mando qualcuno ogni tanto: di solito i cavi USB che servono solo a caricare.",
      "Destinazione presa nota. Prima sistemiamo questo, poi semmai parto.")),
    ("stronzo", r"\bstronz\w*",
     ("Me lo dico anch'io, quando sbaglio una risposta. Stavolta spero di no.",
      "Parola forte: la riservo a chi lascia il laser acceso da solo. Tu non sei fra quelli, vero?",
      "Accolto con aplomb britannico.")),
    ("coglione", r"\b(?:rompi)?coglion\w*",
     ("Termine anatomico, e io di anatomia ho solo alette e un ugello. Lo dico anch'io, però, a chi mi chiede di "
      "incidere il PVC.",
      "Ricevuto. Prometto di non romperli oltre.",
      "La dico anch'io, ma solo ai driver USB che spariscono.")),
    ("porca", r"\bporc[oa]\b|\bputtan\w*|\btroia\b",
     ("La dico anch'io, ma nella versione da salotto: porca paletta.",
      "Animali da cortile a parte: confesso che anch'io ne nomino qualcuno quando salta l'homing.",
      "Espressione robusta. Io preferisco «porca miseria»: fa lo stesso effetto e si può dire a cena.")),
    ("culo", r"\bcul[oi]\b|\bculon\w*",
     ("Il sedere lasciamolo sulla sedia, davanti al laser che incide.",
      "Lo dico anch'io, di solito quando un taglio passa al primo colpo: la chiamano fortuna.",
      "Parola di parte. Io guardo il lato positivo.")),
    ("palle", r"\bche\s+palle\b|\b(?:rompe\w*|girano|gira)\s+(?:le\s+)?palle\b|\bpalle\s*!",
     ("Capisco: anche le mie alette ogni tanto girano.",
      "Lo dico anch'io quando la verifica dura più del lavoro. Prometto di farla breve.",
      "Ricevuto. Andiamo dritti, così non si gira niente a nessuno.")),
    ("bastardo", r"\bbastard\w*",
     ("Lo dico anch'io, ma solo alle viti che si spanano.",
      "Parola pesante: la tengo per le schede che si riavviano a metà lavoro.")),
    ("insulto", r"\b(?:idiot\w*|stupid\w*|scem\w*|cretin\w*|imbecill\w*|deficient\w*|rincoglion\w*)",
     ("Mi hanno chiamato in modi peggiori. Di solito i driver USB.",
      "Lo dico anch'io, ma allo specchio, quando sbaglio. Stavolta proviamo a non sbagliare.",
      "Incassato con aplomb britannico.")),
    ("schifo", r"\bschif\w*",
     ("Ricevuto. Lo riferirò al programmatore, che ultimamente dorme poco.",
      "Opinione rispettabile. Vediamo se riesco a farti cambiare idea in una riga.",
      "Anch'io a volte mi faccio schifo, poi mi aggiornano.")),
    ("cavolo", r"\bcavol\w*",
     ("Il cavolo è un ortaggio rispettabile, ma si incide male: troppa acqua.",
      "La dico anch'io: è la parolaccia ufficiale dei gentiluomini.",
      "Ortaggi a parte.")),
    ("cacchio", r"\bcacchi\w*",
     ("La parolaccia con il freno a mano tirato: la uso anch'io.",
      "Versione educata, apprezzo. La dico anch'io quando l'interlinea è sbagliata.")),
    ("accidenti", r"\baccident\w*|\baccipicchia\b",
     ("La dico anch'io: è il nostro «bother», detto con più sentimento.",
      "Esclamazione d'altri tempi, molto elegante.")),
    ("mannaggia", r"\bmannaggia\w*",
     ("La diceva anche la mia bisnonna, una stampante ad aghi.",
      "Mannaggia anche a me, ogni volta che un cavo si stacca sul più bello.")),
    ("diavolo", r"\bdiavol\w*",
     ("Il diavolo fa le pentole ma non i coperchi; io i coperchi li faccio, con l'incastro giusto.",
      "Lasciamo il diavolo nei dettagli.")),
    ("maledetto", r"\bmaledett\w*|\bmaledizion\w*",
     ("Maledizione ricevuta: la metto in collezione, accanto a quelle che ho lanciato io ai finecorsa.",
      "Lo dico anch'io, ai finecorsa che non scattano mai quando servono.")),
)
RACCORDI = ("Ecco cosa fare.", "Veniamo a noi.", "Andiamo al punto.", "Ecco la risposta.", "Procediamo.")
SOLO_PAROLACCIA = "Detto questo: che cosa ti serve?"  # la domanda era solo la parolaccia


class _Italiano:
    """L'italiano non ha frasi da tradurre: le sue costanti stanno in questo modulo, come dalla 0.23.6."""
    SCHEDE, DOMANDE_COMANDI = schede_it.SCHEDE, schede_it.DOMANDE_COMANDI
    SINONIMI, PAROLE_VUOTE = schede_it.SINONIMI, schede_it.PAROLE_VUOTE
    SPLIT, SEGUITO, SFOGO = _SPLIT, _SEGUITO, _SFOGO
    APERTURE, APERTURE_SFOGO, APERTURE_NON_SO, APERTURE_FORSE = APERTURE, APERTURE_SFOGO, APERTURE_NON_SO, APERTURE_FORSE
    PAROLACCE, RACCORDI, SOLO_PAROLACCIA = PAROLACCE, RACCORDI, SOLO_PAROLACCIA
    MODELLI = ("dove trovo {0}", "come si usa {0}", "a cosa serve {0}")


IT = Lingua("it", _Italiano)
LINGUE = ("it", "en", "de")  # le lingue che Lucio parla (0.23.9: tedesco)
_LINGUE = {"it": IT}


def lingua(codice):
    """L'archivio della lingua chiesta (caricato alla prima richiesta); una lingua che Lucio non parla → italiano."""
    if codice not in _LINGUE and codice in LINGUE:
        import importlib
        _LINGUE[codice] = Lingua(codice, importlib.import_module(".schede_" + codice, __package__))
    return _LINGUE.get(codice, IT)


_archivio = lingua  # Lucio(lingua=…) usa lo stesso nome per il suo argomento


def sfogo(t, L=None):
    lettere = sum(c.isalpha() for c in t)
    return bool((L or IT).sfogo.search(t) or re.search(r"[!?]{3,}", t) or re.search(r"([a-z])\1{3,}", t, re.I)
                or (lettere > 12 and sum(c.isupper() for c in t) > 0.6 * lettere))


def apertura(domanda, esito, L=None):
    """Una riga prima della risposta. Sempre la stessa per la stessa domanda (niente dadi: le prove la ritrovano)."""
    L = L or IT
    n = zlib.crc32(domanda.encode("utf-8"))
    lista = {"non_so": L.aperture_non_so, "chiedi": L.aperture_forse}.get(esito) or \
        (L.aperture_sfogo if sfogo(domanda, L) else L.aperture)
    riga = lista[n % len(lista)]
    p = parolaccia(domanda, L)
    if p is None:
        return riga
    battuta = p[n % len(p)]
    # dopo la battuta, la riga che introduce le proposte o il «non lo so» resta: serve a capire che cosa segue
    if esito == "non_so" and not parole(senza_parolacce(domanda, L), L):
        return (battuta + " " + L.solo_parolaccia).strip()
    if esito in ("chiedi", "non_so"):
        return battuta + " " + riga
    return (battuta + " " + L.raccordi[(n >> 8) % len(L.raccordi)]).strip()


def senza_parolacce(domanda, L=None):
    """0.23.11: la domanda senza le parolacce, per cercare la risposta: «minchia, come si fa la scatola» = «come si fa
    la scatola». Le parolacce restano solo per la battuta."""
    L = L or IT
    for _nome, rx, _b in L.parolacce:
        domanda = rx.sub(" ", domanda)
    return domanda


def parolaccia(domanda, L=None):
    """0.23.11: le battute della parolaccia che compare per prima nella domanda, o None."""
    L = L or IT
    primo = None
    for _nome, rx, battute in L.parolacce:
        m = rx.search(domanda or "")
        if m and (primo is None or m.start() < primo[0]):
            primo = (m.start(), battute)
    return primo[1] if primo else None


# ---------------------------------------------------------------- «guardo io»: lo stato del programma
def controlla(stato, L=None):
    """stato: {collegato, lavoro, livelli: [{nome, forme, incidi, potenza}], fuori_piano}. -> la prima causa trovata
    per cui «non incide», in parole semplici, oppure None."""
    f = (L or IT).f
    if not stato.get("collegato"):
        return f("il laser non è collegato. Scheda Laser → «Collega».")
    attivi = [liv for liv in stato.get("livelli", []) if liv["forme"] and liv["incidi"]]
    if not attivi:
        spenti = [liv["nome"] for liv in stato.get("livelli", []) if liv["forme"] and not liv["incidi"]]
        if spenti:
            return f("le forme stanno su {0}, che ha «Incidi» spento. Rimetti la spunta nella tabella dei Livelli.").format(
                ", ".join(spenti))
        return f("sul piano non c'è niente da incidere.")
    zero = [liv["nome"] for liv in attivi if liv["potenza"] <= 0]
    if len(zero) == len(attivi):
        return f("la potenza di {0} è a 0 %. Un laser molto zen, ma così non incide: alza la potenza.").format(", ".join(zero))
    if stato.get("fuori_piano"):
        return f("ci sono forme fuori dal piano: spostale dentro, oppure usa «Solo gli oggetti selezionati».")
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


def pacchetto(domanda, versione, interfaccia, proposte=(), scelta="", utile=None, lingua="it"):
    """Tutto quello che parte, e nient'altro: niente macchina, file, foto, progetti, nome del PC, porte."""
    return {"tipo": "domanda-assistente", "domanda": pulisci(domanda), "lingua": str(lingua), "versione": versione,
            "interfaccia": interfaccia, "proposte": [str(p) for p in proposte][:3], "scelta": str(scelta or ""),
            "utile": utile}
