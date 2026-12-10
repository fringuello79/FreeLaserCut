# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Ore di lavoro del laser e promemoria di manutenzione (0.23.15, richiesta di Costanzo, 9/12/2026: «un contatore delle
ore totali di lavoro del laser per tutti i lavori eseguiti… statistiche divise tra ore di incisione e ore di taglio…
un promemoria per la manutenzione al raggiungimento di una certa soglia di ore di incisione o di taglio»).

MODELLO DEL DATO
Unità: secondi (con i decimi) nel file; ore e minuti sullo schermo.
Di chi è il dato: di una macchina. Chiave = nome del profilo, come il file del profilo (`chiave`).
Contatori di una macchina (CAMPI), che crescono soltanto:
  lavoro     tempo dei lavori, senza le pause (misurato dall'orologio del lavoro, job_clock.JobClock.active)
  acceso     la parte di quel tempo con il raggio acceso
  incisione  acceso, nei livelli Riempimento, Riempimento offset e Immagine (e nel contorno ripassato dopo)
  taglio     acceso, nei livelli Linea
  altro      acceso, nei lavori senza livelli (G-code aperti da fuori, prove, puntini delle calibrazioni)
più `lavori` (quanti lavori) e `finiti` (quanti arrivati in fondo).
Invarianti: incisione + taglio + altro = acceso ≤ lavoro; nessun contatore diminuisce mai da solo.

COME SI MISURA
Il tempo di un lavoro è misurato. La divisione fra spento/acceso e fra incisione/taglio/altro si fa in proporzione alla
stima riga per riga (la stessa del «tempo che manca»: gcode_preview.parse), fino alla riga a cui il lavoro è
arrivato: un lavoro fermato a metà conta per la parte fatta (`Piano.dividi`). L'invio delle righe non si tocca.
Incisione o taglio lo decide il modo del livello (decisione di Ale, 9/12/2026): una Linea a bassa potenza conta come
taglio. Non contano: simulatore, verifica, spostamenti a mano, Contorno, Puntino e Lucciola.

TUTTO IL RESTO È UNA DIFFERENZA
Parziale, «laser cambiato» e promemoria non hanno contatori loro: ricordano il valore dei contatori in un certo
momento (`da`) e mostrano la differenza. Così non possono andare fuori passo fra loro.
Le «ore già fatte» scritte a mano (`iniziali`) si sommano al laser acceso di questo laser finché non lo si cambia.

FILE
`contaore.json` nella cartella dei dati del programma, scritto senza mai lasciarlo a metà (safe_write) e con una copia
di riserva. Durante un lavoro il parziale di quel lavoro si salva ogni minuto (`in_corso`): se il programma si chiude
male, al prossimo avvio quella parte entra nei contatori. Un file rovinato non ferma niente: si riparte dalla copia di
riserva, o da zero, e quello rovinato resta accanto con un altro nome. Niente esce dal computer.

PIÙ FINESTRE INSIEME (due laser sullo stesso computer)
Ogni finestra del programma è un processo con il suo `Contaore` sullo stesso file. Per non cancellarsi le ore a
vicenda, ogni modifica rilegge prima il file, cambia e riscrive (`_rileggi`). Il lavoro «in corso» è segnato con la
sigla della finestra che lo sta facendo: all'avvio una finestra raccoglie solo quello rimasto da lei (chiusa male) o da
una finestra che non c'è più, mai quello di una finestra che sta lavorando adesso.
Nessuna dipendenza da Qt.
"""
import json
import math
import os
import re
import time

CAMPI = ("lavoro", "acceso", "incisione", "taglio", "altro")
CONTA = ("incisione", "taglio", "acceso", "lavoro")  # che cosa può guardare un promemoria
MODI_INCISIONE = ("fill", "offset_fill", "image")
MODI_TAGLIO = ("line",)
FILE = "contaore.json"
RIMANDA_S = 3600.0  # «Più tardi»: il promemoria torna dopo un'altra ora di quel contatore
MAX_PROMEMORIA = 12
MAX_ORE = 200000.0  # limite delle ore scritte a mano (circa 23 anni di fila)
VERSIONE = 1

_LIVELLO = re.compile(r"^;\s*livello\s.*?·\s*([a-z_]+)\s*·")


def _oggi():
    return time.strftime("%Y-%m-%d")


def _num(v, default=0.0):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    return v if math.isfinite(v) and v >= 0 else default


def categoria(modo):
    """Modo del livello -> «incisione», «taglio» o «altro»."""
    if modo in MODI_TAGLIO:
        return "taglio"
    if modo in MODI_INCISIONE:
        return "incisione"
    return "altro"


def chiave(profile):
    """La macchina a cui vanno le ore: il nome del profilo, ripulito come nel nome del suo file."""
    name = str(getattr(profile, "name", "") or "")
    return re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_") or "profilo"


# ======================================================================= divisione di un lavoro
def tratti_dai_livelli(layers, shift=0):
    """Dal lavoro preparato (gcode.LayerStats: mode, start, lines) -> [(prima riga, riga dopo l'ultima, categoria)]
    nelle righe del programma mandato (riga del programma = riga del lavoro + shift, per le riprese)."""
    out = []
    for st in layers or []:
        a = int(getattr(st, "start", 0)) + int(shift)
        b = a + int(getattr(st, "lines", 0))
        if b > a:
            out.append((a, b, categoria(getattr(st, "mode", ""))))
    return out


def tratti_dai_commenti(lines):
    """Da un G-code scritto da FreeLaserCut e riaperto: le righe «; livello NOME · modo · …» dicono dove comincia ogni
    livello. -> come tratti_dai_livelli; [] se il file non ha quelle righe (allora è tutto «altro»)."""
    inizi = []
    for i, ln in enumerate(lines):
        if ln[:1] == ";" and ln.startswith("; livello"):
            m = _LIVELLO.match(ln)
            if m:
                inizi.append((i, categoria(m.group(1))))
    return [(a, (inizi[k + 1][0] if k + 1 < len(inizi) else len(lines)), cat) for k, (a, cat) in enumerate(inizi)]


class Piano:
    """La stima di un lavoro, riga per riga, già divisa: per ogni riga del programma mandato (com'è stato dato a
    stream_job, commenti compresi) i secondi stimati cumulati in tutto e a laser acceso per categoria."""

    def __init__(self, tot, acc):
        self.tot = tot  # array: secondi stimati cumulati fino a ogni riga compresa
        self.acc = acc  # {categoria: array cumulato dei secondi a laser acceso}

    @classmethod
    def da_anteprima(cls, preview, n_righe, tratti=()):
        """preview: gcode_preview.parse delle stesse righe (segs con la colonna «brucia», seg_times, seg_line).
        tratti: [(da, a, categoria)] in righe del programma; fuori dai tratti è «altro». -> Piano o None."""
        try:
            import numpy as np

            times = np.asarray(getattr(preview, "seg_times", ()), float)
            righe = np.asarray(getattr(preview, "seg_line", ()), np.int64)
            segs = getattr(preview, "segs", None)
            if segs is None or not len(times) or len(times) != len(righe) or len(segs) != len(times):
                return None
            n = int(max(int(n_righe), int(righe.max()) + 1))
            brucia = np.asarray(segs)[:, 5] > 0
            times = np.where(np.isfinite(times) & (times > 0), times, 0.0)
            cat = np.zeros(n, np.int8)  # 0 altro, 1 incisione, 2 taglio
            for a, b, nome in tratti:
                a, b = max(0, int(a)), min(n, int(b))
                if b > a:
                    cat[a:b] = 1 if nome == "incisione" else 2 if nome == "taglio" else 0
            tot = np.cumsum(np.bincount(righe, weights=times, minlength=n))
            acc = {}
            for k, nome in enumerate(("altro", "incisione", "taglio")):
                sel = brucia & (cat[righe] == k)
                acc[nome] = np.cumsum(np.bincount(righe[sel], weights=times[sel], minlength=n))
            if not (tot[-1] > 0):
                return None
            return cls(tot, acc)
        except Exception:  # noqa: BLE001 — un conto che non torna non deve mai disturbare un lavoro
            return None

    def dividi(self, secondi, riga=None, da_riga=0):
        """secondi: tempo vero del lavoro (senza pause). riga: ultima riga eseguita (None = tutte). da_riga: prima
        riga eseguita in questo giro (una ripresa parte da metà: quello che viene prima è già stato contato).
        -> {lavoro, acceso, incisione, taglio, altro} in secondi, nelle proporzioni della stima fra quelle due righe."""
        secondi = _num(secondi)
        n = len(self.tot)
        k = n - 1 if riga is None else min(max(int(riga), 0), n - 1)
        a = min(max(int(da_riga or 0), 0), n)

        def fra(arr):
            return max(0.0, float(arr[k]) - (float(arr[a - 1]) if a > 0 else 0.0)) if k >= a else 0.0

        fatto = fra(self.tot)
        out = {"lavoro": secondi, "acceso": 0.0, "incisione": 0.0, "taglio": 0.0, "altro": 0.0}
        if fatto <= 0 or secondi <= 0:
            return out
        scala = secondi / fatto
        for nome in ("incisione", "taglio", "altro"):
            out[nome] = max(0.0, fra(self.acc[nome]) * scala)
        out["acceso"] = min(secondi, out["incisione"] + out["taglio"] + out["altro"])
        somma = out["incisione"] + out["taglio"] + out["altro"]
        if somma > out["acceso"] > 0:  # arrotondamenti: la somma delle parti resta uguale al laser acceso
            for nome in ("incisione", "taglio", "altro"):
                out[nome] *= out["acceso"] / somma
        return out


def senza_piano(secondi):
    """Un lavoro di cui non c'è la stima: si conta il tempo, non il laser acceso (che non si sa)."""
    return {"lavoro": _num(secondi), "acceso": 0.0, "incisione": 0.0, "taglio": 0.0, "altro": 0.0}


# ======================================================================= archivio
def _vuoti():
    return {k: 0.0 for k in CAMPI} | {"lavori": 0, "finiti": 0}


def _conti(d):
    """I contatori letti da un file, ripuliti (numeri non negativi) e con gli invarianti rimessi a posto."""
    d = d if isinstance(d, dict) else {}
    out = {k: _num(d.get(k)) for k in CAMPI}
    out["lavori"] = int(_num(d.get("lavori")))
    out["finiti"] = min(out["lavori"], int(_num(d.get("finiti"))))
    parti = out["incisione"] + out["taglio"] + out["altro"]
    if abs(parti - out["acceso"]) > 0.5:
        out["acceso"] = parti
    out["lavoro"] = max(out["lavoro"], out["acceso"])
    return out


def _promemoria(p, tot):
    if not isinstance(p, dict):
        return None
    nome = str(p.get("nome", "") or "").strip()[:80]
    conta = p.get("conta")
    ogni = _num(p.get("ogni"))
    if not nome or conta not in CONTA or ogni < 60.0:
        return None
    da = min(_num(p.get("da")), tot[conta])  # mai «fatto» più avanti del contatore
    out = {"id": str(p.get("id") or f"p{int(time.time() * 1000) % 10**9}"), "nome": nome, "conta": conta, "ogni": ogni,
           "da": da, "fatto": str(p.get("fatto", "") or "")[:10]}
    rim = p.get("rimandato")
    if rim is not None and _num(rim, -1.0) >= 0:
        out["rimandato"] = _num(rim)
    return out


def _macchina(d):
    d = d if isinstance(d, dict) else {}
    tot = _conti(d.get("tot"))
    out = {"nome": str(d.get("nome", "") or "")[:120], "dal": str(d.get("dal", "") or _oggi())[:10], "tot": tot,
           "iniziali": min(_num(d.get("iniziali")), MAX_ORE * 3600.0)}

    def segno(v):
        v = v if isinstance(v, dict) else {}
        da = _conti(v.get("da"))
        for k in CAMPI + ("lavori", "finiti"):  # un segno non può stare più avanti dei contatori
            da[k] = min(da[k], tot[k])
        return {"dal": str(v.get("dal", "") or out["dal"])[:10], "da": da}

    out["parziale"] = segno(d.get("parziale"))
    out["laser"] = segno(d.get("laser"))
    out["laser"]["cambiato"] = bool((d.get("laser") or {}).get("cambiato")) if isinstance(d.get("laser"), dict) else False
    out["promemoria"] = [q for q in (_promemoria(p, tot) for p in (d.get("promemoria") or [])[:MAX_PROMEMORIA]) if q]
    ids = set()
    for k, p in enumerate(out["promemoria"]):  # identificativi diversi fra loro
        if p["id"] in ids:
            p["id"] = f"{p['id']}-{k}"
        ids.add(p["id"])
    if isinstance(d.get("in_corso"), dict):  # {sigla della finestra: parte fatta finora}
        corso = {str(tk)[:64]: {k: _num(v.get(k)) for k in CAMPI}
                 for tk, v in d["in_corso"].items() if isinstance(v, dict)}
        if corso:
            out["in_corso"] = corso
    return out


def _somma(tot, parte, finito=None):
    """Aggiunge ai contatori la parte di un lavoro, tenendo gli invarianti."""
    parte = {k: _num(parte.get(k)) for k in CAMPI}
    parti = parte["incisione"] + parte["taglio"] + parte["altro"]
    parte["acceso"] = parti
    parte["lavoro"] = max(parte["lavoro"], parti)
    for k in CAMPI:
        tot[k] = round(tot[k] + parte[k], 1)
    tot["acceso"] = round(tot["incisione"] + tot["taglio"] + tot["altro"], 1)
    tot["lavoro"] = max(tot["lavoro"], tot["acceso"])
    if finito is not None:
        tot["lavori"] += 1
        tot["finiti"] += 1 if finito else 0


class Contaore:
    """Le ore di tutte le macchine, con il loro file. Ogni metodo che cambia qualcosa salva subito."""

    def __init__(self, folder, token="", viva=None):
        """token: sigla di questa finestra ("" = la principale). viva(sigla) -> True se quella finestra c'è ancora
        (None: non si sa, e allora si raccoglie solo il lavoro rimasto da questa stessa finestra)."""
        self.path = os.path.join(folder, FILE)
        self.token = str(token or "") or "principale"
        self._viva = viva
        self.macchine = {}
        self.nota = ""  # che cosa è successo leggendo il file (per il rapporto): "", "riserva", "rovinato"
        self.errore = ""  # ultimo errore di scrittura (il programma va avanti lo stesso)
        self._mtime = None
        self._leggi()

    # ------------------------------------------------------------------ file
    def _carica(self, path):
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        if not isinstance(d, dict) or not isinstance(d.get("macchine"), dict):
            raise ValueError("contaore: struttura non valida")
        return {str(k)[:120]: _macchina(v) for k, v in d["macchine"].items()}

    def _leggi(self):
        if not os.path.exists(self.path):
            if os.path.exists(self.path + ".bak"):  # il file è sparito ma la copia c'è
                try:
                    self.macchine, self.nota = self._carica(self.path + ".bak"), "riserva"
                except Exception:  # noqa: BLE001
                    self.macchine = {}
            self._recupera()
            return
        try:
            self.macchine = self._carica(self.path)
        except Exception:  # noqa: BLE001 — file rovinato: si prova la copia di riserva, poi si riparte da zero
            try:
                os.replace(self.path, self.path + time.strftime(".rovinato-%Y%m%d-%H%M%S"))
            except OSError:
                pass
            try:
                self.macchine, self.nota = self._carica(self.path + ".bak"), "riserva"
            except Exception:  # noqa: BLE001
                self.macchine, self.nota = {}, "rovinato"
        self._recupera()

    def _recupera(self):
        """Un lavoro rimasto «in corso» da questa finestra (chiusa male) o da una finestra che non c'è più: quella
        parte entra nei contatori. Quello di una finestra che sta lavorando adesso non si tocca."""
        cambiato = False
        for m in self.macchine.values():
            corso = m.get("in_corso") or {}
            for tk in list(corso):
                mia = tk == self.token
                try:
                    sparita = not mia and self._viva is not None and not self._viva(tk)
                except Exception:  # noqa: BLE001
                    sparita = False
                if mia or sparita:
                    _somma(m["tot"], corso.pop(tk), finito=False)
                    cambiato = True
            if not corso:
                m.pop("in_corso", None)
        if cambiato or self.nota:
            self.salva()
        self._segna()

    def _segna(self):
        try:
            self._mtime = os.path.getmtime(self.path)
        except OSError:
            self._mtime = None

    def _rileggi(self):
        """Prima di ogni modifica: il file com'è adesso (un'altra finestra può averlo cambiato). Se non si legge,
        resta quello che c'è in memoria."""
        try:
            if os.path.exists(self.path):
                self.macchine = self._carica(self.path)
                self._segna()
        except Exception:  # noqa: BLE001
            pass

    def aggiorna_da_file(self):
        """Per chi mostra i numeri: rilegge solo se il file è cambiato. -> True se ha riletto."""
        try:
            mt = os.path.getmtime(self.path)
        except OSError:
            return False
        if mt == self._mtime:
            return False
        self._rileggi()
        return True

    def salva(self):
        """-> True se il file è stato scritto. Mai un'eccezione: le ore non devono fermare un lavoro."""
        try:
            text = json.dumps({"versione": VERSIONE, "macchine": self.macchine}, ensure_ascii=False, indent=1)
            from . import safe_write

            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            if os.path.exists(self.path):
                try:  # la copia di riserva è il file buono di prima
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

    # ------------------------------------------------------------------ macchine
    def macchina(self, key, nome=""):
        m = self.macchine.get(key)
        if m is None:
            m = self.macchine[key] = _macchina({"nome": nome})
        elif nome and m.get("nome") != nome:
            m["nome"] = str(nome)[:120]
        return m

    def chiavi(self):
        return sorted(self.macchine, key=lambda k: (self.macchine[k].get("nome") or k).lower())

    # ------------------------------------------------------------------ lavori
    def in_corso(self, key, parte, nome=""):
        """Il lavoro che sta girando, fin qui (si chiama ogni minuto). Non tocca i contatori."""
        self._rileggi()
        m = self.macchina(key, nome)
        m.setdefault("in_corso", {})[self.token] = {k: round(_num(parte.get(k)), 1) for k in CAMPI}
        return self.salva()

    def fine_lavoro(self, key, parte, finito, nome=""):
        """Un lavoro è finito (bene o no): la sua parte entra nei contatori. -> i promemoria scaduti adesso."""
        self._rileggi()
        m = self.macchina(key, nome)
        corso = m.get("in_corso") or {}
        corso.pop(self.token, None)
        if not corso:
            m.pop("in_corso", None)
        if _num(parte.get("lavoro")) > 0:
            _somma(m["tot"], parte, finito=bool(finito))
        self.salva()
        return self.scaduti(key)

    # ------------------------------------------------------------------ letture
    def conti(self, key, quale="laser"):
        """I contatori da mostrare. quale: «tot» (tutta la macchina), «laser» (dal cambio del laser, o da sempre, con
        le ore scritte a mano), «parziale». -> {campi…, lavori, finiti, dal, iniziali}"""
        m = self.macchine.get(key) or _macchina({})
        tot = m["tot"]
        if quale == "tot":
            out = dict(tot)
            out.update(dal=m["dal"], iniziali=m["iniziali"])
            out["acceso"] += m["iniziali"]
            out["lavoro"] += m["iniziali"]
            return out
        seg = m["parziale"] if quale == "parziale" else m["laser"]
        out = {k: max(0.0, tot[k] - seg["da"][k]) for k in CAMPI}
        out["lavori"] = max(0, tot["lavori"] - seg["da"]["lavori"])
        out["finiti"] = max(0, tot["finiti"] - seg["da"]["finiti"])
        out["dal"] = seg["dal"]
        out["iniziali"] = 0.0
        if quale == "laser" and not m["laser"].get("cambiato"):
            out["iniziali"] = m["iniziali"]
            out["acceso"] += m["iniziali"]
            out["lavoro"] += m["iniziali"]
        return out

    # ------------------------------------------------------------------ azzeramenti e ore scritte a mano
    def azzera_parziale(self, key):
        self._rileggi()
        m = self.macchina(key)
        m["parziale"] = {"dal": _oggi(), "da": dict(m["tot"])}
        return self.salva()

    def laser_cambiato(self, key):
        """Modulo laser o tubo nuovo: le ore di «questo laser» ripartono da zero. Il totale della macchina resta."""
        self._rileggi()
        m = self.macchina(key)
        m["laser"] = {"dal": _oggi(), "da": dict(m["tot"]), "cambiato": True}
        return self.salva()

    def set_iniziali(self, key, ore):
        """Ore di laser acceso fatte prima che FreeLaserCut cominciasse a contare."""
        self._rileggi()
        m = self.macchina(key)
        m["iniziali"] = min(_num(ore), MAX_ORE) * 3600.0
        return self.salva()

    # ------------------------------------------------------------------ promemoria
    def promemoria(self, key):
        """-> [{id, nome, conta, ogni, passati, mancano, scaduto, fatto}] (secondi)."""
        m = self.macchine.get(key)
        if not m:
            return []
        out = []
        for p in m["promemoria"]:
            passati = max(0.0, m["tot"][p["conta"]] - p["da"])
            out.append({"id": p["id"], "nome": p["nome"], "conta": p["conta"], "ogni": p["ogni"], "passati": passati,
                        "mancano": p["ogni"] - passati, "scaduto": passati >= p["ogni"], "fatto": p["fatto"]})
        return out

    def scaduti(self, key):
        """I promemoria da dire adesso: scaduti e non rimandati («Più tardi» li tace per un'altra ora di lavoro)."""
        m = self.macchine.get(key)
        if not m:
            return []
        out = []
        for p, vista in zip(m["promemoria"], self.promemoria(key)):
            if vista["scaduto"] and m["tot"][p["conta"]] >= p.get("rimandato", 0.0):
                out.append(vista)
        return out

    def _trova(self, key, pid):
        m = self.macchine.get(key)
        for p in (m["promemoria"] if m else []):
            if p["id"] == pid:
                return m, p
        return None, None

    def aggiungi_promemoria(self, key, nome, conta, ore):
        """-> id del promemoria nuovo, o None se i dati non vanno (nome vuoto, ore troppo poche, troppi promemoria)."""
        self._rileggi()
        m = self.macchina(key)
        if len(m["promemoria"]) >= MAX_PROMEMORIA:
            return None
        p = _promemoria({"nome": nome, "conta": conta, "ogni": _num(ore) * 3600.0, "da": m["tot"].get(conta, 0.0),
                         "id": f"p{int(time.time() * 1000)}-{len(m['promemoria'])}"}, m["tot"])
        if p is None:
            return None
        m["promemoria"].append(p)
        self.salva()
        return p["id"]

    def cambia_promemoria(self, key, pid, nome, conta, ore):
        self._rileggi()
        m, p = self._trova(key, pid)
        if p is None:
            return False
        q = _promemoria({"id": pid, "nome": nome, "conta": conta, "ogni": _num(ore) * 3600.0,
                         # cambiando contatore il conto riparte da adesso; se no resta dov'era
                         "da": p["da"] if conta == p["conta"] else m["tot"].get(conta, 0.0), "fatto": p["fatto"]},
                        m["tot"])
        if q is None:
            return False
        p.clear()
        p.update(q)
        return self.salva()

    def togli_promemoria(self, key, pid):
        self._rileggi()
        m, p = self._trova(key, pid)
        if p is None:
            return False
        m["promemoria"].remove(p)
        return self.salva()

    def fatto(self, key, pid):
        """Manutenzione fatta: il promemoria riparte da adesso."""
        self._rileggi()
        m, p = self._trova(key, pid)
        if p is None:
            return False
        p["da"] = m["tot"][p["conta"]]
        p["fatto"] = _oggi()
        p.pop("rimandato", None)
        return self.salva()

    def piu_tardi(self, key, pid):
        """Non adesso: se ne riparla dopo un'altra ora di quel contatore."""
        self._rileggi()
        m, p = self._trova(key, pid)
        if p is None:
            return False
        p["rimandato"] = m["tot"][p["conta"]] + RIMANDA_S
        return self.salva()

    # ------------------------------------------------------------------ uscite
    def csv(self, key):
        """Le ore di una macchina in un testo CSV (punto e virgola, ore con due decimali)."""
        righe = ["voce;laser acceso (h);incisione (h);taglio (h);altro (h);lavoro (h);lavori;dal"]
        for nome, quale in (("questo laser", "laser"), ("parziale", "parziale"), ("macchina", "tot")):
            c = self.conti(key, quale)
            righe.append(";".join([nome] + [f"{c[k] / 3600.0:.2f}" for k in ("acceso", "incisione", "taglio", "altro",
                                                                              "lavoro")] + [str(c["lavori"]), c["dal"]]))
        return "\n".join(righe) + "\n"

    def riassunto(self, key):
        """Una riga per il rapporto dell'assistenza: solo i totali, nessun nome."""
        if key not in self.macchine:
            return ""
        c = self.conti(key, "laser")
        return (f"laser acceso {ore_testo(c['acceso'])} (incisione {ore_testo(c['incisione'])}, taglio "
                f"{ore_testo(c['taglio'])}, altro {ore_testo(c['altro'])}) · lavoro {ore_testo(c['lavoro'])} · "
                f"{c['lavori']} lavori dal {c['dal']}")


def ore_testo(sec):
    """Secondi -> «123 h 40 min» (sotto l'ora «40 min», sotto il minuto «0 min»)."""
    m = int(_num(sec) // 60)
    h, m = divmod(m, 60)
    return f"{h} h {m:02d} min" if h else f"{m} min"
