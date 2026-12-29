# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Comandi da remoto (per Claude via MCP): un piccolo server locale dentro FreeLaserCut.

Ascolta solo su 127.0.0.1. Ogni richiesta è una riga JSON {"token", "cmd", "args"} e riceve una riga
JSON {"ok", "result" | "error"}. Il token sta in %APPDATA%\\FreeLaserCut\\remote.json e lo legge il server MCP.

Sicurezza: disegnare, modificare, importare, salvare e muovere la testa si può fare da remoto.
Avviare un lavoro col laser NO: il comando prepara il lavoro e apre la conferma sullo schermo,
che deve premere una persona davanti alla macchina.

0.23.19: il collegamento è SPENTO di serie. Lo accende la persona da Aiuto → Collega a Claude (MCP); la scelta sta in
%APPDATA%\\FreeLaserCut\\mcp.json ({"on": true|false}), che legge anche il server MCP: con il collegamento spento non
apre FreeLaserCut e risponde a Claude che va acceso. Spento = nessuna porta in ascolto e nessun remote.json.

0.25.0: disegnare e comandare la macchina sono due permessi diversi. I comandi della macchina (collegare, homing,
movimenti, contorno, aria, impostazioni, riprendere) sono rifiutati finché la persona non spunta la seconda casella
nella stessa finestra; anche allora ogni movimento passa da una conferma sullo schermo. Pausa e Stop passano sempre.
"""
import base64
import json
import math
import os
import secrets
import time

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QTransform
from PySide6.QtNetwork import QHostAddress, QTcpServer

from .core import gcode, gcode as _g, materials, ops, shapes_lib, variables  # noqa: F401
from .core.document import (
    LAYER_COLORS, MODES, EllipseShape, GroupShape, ImageShape, PathShape, PolygonShape, RectShape, SpecialShape,
    TextShape,
)
from .i18n import tr
from .profile import config_dir

PORT = 47321


def info_path():
    return os.path.join(config_dir(), "remote.json")


def scelta_path():
    """0.23.19: la scelta della persona (collegamento acceso o spento), letta anche dal server MCP."""
    return os.path.join(config_dir(), "mcp.json")


def leggi_scelta():
    """-> True (acceso), False (spento) o None (la persona non ha ancora scelto)."""
    try:
        with open(scelta_path(), encoding="utf-8") as fh:
            v = json.load(fh)
    except (OSError, ValueError):
        return None
    return v.get("on") is True if isinstance(v, dict) else None


def leggi_macchina():
    """0.25.0: la persona ha permesso anche i comandi della macchina? Di serie (e nei file di prima) no."""
    try:
        with open(scelta_path(), encoding="utf-8") as fh:
            v = json.load(fh)
    except (OSError, ValueError):
        return False
    return isinstance(v, dict) and v.get("macchina") is True


_macchina_ora = None  # 0.25.1: il permesso in uso, tenuto in memoria


def permesso_macchina():
    """0.25.1: il permesso dei comandi della macchina che vale adesso. Il file si legge una volta sola, all'avvio; poi
    lo cambia soltanto la casella della finestra (scrivi_scelta). Prima si rileggeva a ogni comando, e un altro programma
    capace di scrivere quel file poteva darsi il permesso da solo a programma aperto."""
    global _macchina_ora
    if _macchina_ora is None:
        _macchina_ora = leggi_macchina()
    return _macchina_ora


def scrivi_scelta(on, macchina=None):
    """`macchina` None = resta com'era."""
    global _macchina_ora
    if macchina is None:
        macchina = permesso_macchina()
    _macchina_ora = bool(macchina)
    try:
        os.makedirs(config_dir(), exist_ok=True)
        with open(scelta_path(), "w", encoding="utf-8") as fh:
            json.dump({"on": bool(on), "macchina": bool(macchina)}, fh)
        return True
    except OSError:
        return False


def gia_usato():
    """0.23.19: la persona aveva già collegato FreeLaserCut a Claude? (il server MCP ha lasciato il suo diario, oppure
    la configurazione di Claude per desktop o di Claude Code contiene «freelasercut»). Serve a chiederle una volta sola
    se tenere acceso il collegamento, invece di spegnerglielo di colpo."""
    if os.path.exists(os.path.join(config_dir(), "mcp.log")):
        return True
    try:
        from .ui.dialogs_claude import config_paths
        paths = list(config_paths())
    except Exception:  # noqa: BLE001
        paths = []
    paths.append(os.path.join(os.path.expanduser("~"), ".claude.json"))
    for p in paths:
        try:
            with open(p, encoding="utf-8") as fh:
                cfg = json.load(fh)
        except (OSError, ValueError):
            continue
        if not isinstance(cfg, dict):
            continue
        if "freelasercut" in (cfg.get("mcpServers") or {}):
            return True
        for prj in (cfg.get("projects") or {}).values():  # Claude Code: anche i server aggiunti a un progetto
            if isinstance(prj, dict) and "freelasercut" in (prj.get("mcpServers") or {}):
                return True
    return False


def read_info():
    try:
        with open(info_path(), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


class RemoteError(Exception):
    """`codice`: parola fissa per chi legge la risposta da programma (il testo può cambiare)."""

    def __init__(self, testo, codice="errore"):
        super().__init__(testo)
        self.codice = codice


# 0.25.0: azioni di flc_machine. LIBERE: leggere e fermare, sempre. CON_PERMESSO: serve la seconda casella.
# CON_CONFERMA: in più, la persona dice di sì sullo schermo (una volta, o per dieci minuti). start_job apre già la
# sua conferma di sempre. Un'azione che non sta in nessun elenco è sconosciuta e viene rifiutata.
MACCHINA_LIBERE = frozenset({"console", "pause", "stop"})
MACCHINA_CON_PERMESSO = frozenset({"connect", "disconnect", "start_job", "air_off"})
MACCHINA_CON_CONFERMA = frozenset({"setting", "home", "unlock", "goto", "frame", "resume", "air_on"})
CONFERMA_S = 60  # senza risposta la domanda si chiude da sola: vale no
FIDUCIA_S = 600  # «Consenti per 10 minuti»
# si chiede ogni volta, anche in quei dieci minuti: cambiare la scheda e riaccendere il laser su un lavoro in pausa
MACCHINA_SEMPRE_CHIEDI = frozenset({"setting", "resume"})

# 0.25.1: finché la domanda del Contorno è aperta il disegno non si cambia da fuori: la persona dice di sì a quello che
# vede, e il giro sarebbe un altro. Restano i comandi che leggono soltanto e quelli della macchina (Pausa e Stop)
CON_DOMANDA_LIBERI = frozenset({"status", "list_shapes", "list_layers", "list_forms", "list_fonts", "list_materials",
                                "snapshot", "camera", "machine"})


# 0.23.15: comandi che lavorano sulle forme del piano attivo e accettano «plate» (numero da 1 o nome del piano).
# Senza «plate» resta tutto come prima (piano attivo). Con «plate», quelli di sola lettura leggono quel piano senza
# cambiare ciò che la persona sta guardando; gli altri lo rendono prima il piano attivo, così ciò che Claude disegna
# finisce dove ha detto anche se nel frattempo la persona ha cambiato piano, e si vede.
PIANO_LETTURA = frozenset({"list_shapes", "snapshot"})
PIANO_SCRITTURA = frozenset({"add_shape", "add_text", "select", "delete", "transform", "set_text", "set_shape_layer",
                             "arrange", "offset", "array", "undo", "redo", "import_file", "trace_image",
                             "estimate_job", "save_gcode"})
PIANO_CMDS = PIANO_LETTURA | PIANO_SCRITTURA
PIANO_MACCHINA = ("frame", "start_job")  # flc_machine: «plate» conta solo per queste azioni
NOME_PIANO_MAX = 80


class RemoteServer:
    def __init__(self, win, ascolta=False):
        """0.23.19: l'oggetto c'è sempre (comandi e diario della scheda), ma ascolta sulla porta solo se acceso."""
        self.win = win
        permesso_macchina()  # 0.25.1: si legge adesso, all'avvio, non al primo comando
        self.token = secrets.token_hex(16)
        self.server = QTcpServer()
        self.server.newConnection.connect(self._new)
        self.port = None
        self._socks = []
        self._domanda = None  # 0.25.0: conferma di un movimento aperta sullo schermo
        self._domanda_di = ""  # e per quale azione
        self._fiducia_fino = 0.0  # «Consenti per 10 minuti» (orologio monotono)
        if ascolta:
            self.accendi()
        self.log = []  # ultimi comandi ricevuti (mostrati nella barra di stato)
        from collections import deque

        self.console = deque(maxlen=200)  # ultime righe scambiate con la scheda (per la diagnosi)
        win.ctl.line_received.connect(lambda l: self._cons("<", l))
        win.ctl.line_sent.connect(lambda l: self._cons(">", l))

    @property
    def acceso(self):
        return bool(self.port) and self.server.isListening()

    def accendi(self):
        """Apre la porta (solo 127.0.0.1) con una chiave nuova e scrive remote.json. -> True se è in ascolto."""
        if self.acceso:
            return True
        self.token = secrets.token_hex(16)
        self.port = None
        for port in (PORT, PORT + 1, PORT + 2, 0):
            if self.server.listen(QHostAddress.LocalHost, port):
                self.port = self.server.serverPort()
                break
        if self.port:
            try:
                with open(info_path(), "w", encoding="utf-8") as fh:
                    json.dump({"port": self.port, "token": self.token, "pid": os.getpid()}, fh)
            except OSError:
                pass
        return bool(self.port)

    def spegni(self):
        """Chiude la porta e le connessioni aperte, cambia la chiave e toglie remote.json (se è di questa copia)."""
        self.server.close()
        for s in list(self._socks):
            try:
                s.abort()
            except RuntimeError:  # già distrutta da Qt
                pass
        self._socks = []
        self.port = None
        self.token = secrets.token_hex(16)  # una chiave letta prima non vale più
        self.togli_fiducia()
        _togli_info()

    def togli_fiducia(self):
        """0.25.0: finiscono i «10 minuti» e la domanda rimasta aperta si chiude con un no."""
        self._fiducia_fino = 0.0
        if self._domanda is not None:
            self._domanda.reject()

    def _cons(self, d, line):
        line = str(line)
        if line.startswith("<") and line.endswith(">") and self.console and self.console[-1][2] == line:
            return  # stati ripetuti uguali: non servono
        import time as _t

        self.console.append((_t.strftime("%H:%M:%S"), d, line))

    # ------------------------------------------------------------ rete
    def _new(self):
        while self.server.hasPendingConnections():
            s = self.server.nextPendingConnection()
            if not self.acceso:  # spento mentre la connessione arrivava
                s.abort()
                continue
            self._socks.append(s)
            s.destroyed.connect(lambda *_a, s=s: self._socks.remove(s) if s in self._socks else None)
            s.setProperty("buf", b"")
            s.readyRead.connect(lambda s=s: self._read(s))
            s.disconnected.connect(s.deleteLater)

    def _read(self, sock):
        from .makerhub_link import _alive

        if not _alive(sock):  # 0.23.16: segnale arrivato dopo la chiusura della connessione
            return
        buf = bytes(sock.property("buf") or b"") + bytes(sock.readAll())
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            reply = self.handle(line)
            if not _alive(sock):  # chiusa mentre il comando lavorava: la risposta non ha più dove andare
                return
            sock.write((json.dumps(reply, ensure_ascii=False) + "\n").encode("utf-8"))
            sock.flush()
        sock.setProperty("buf", buf)

    def handle(self, raw):
        try:
            req = json.loads(raw.decode("utf-8"))
        except ValueError:
            return {"ok": False, "error": "richiesta non valida", "code": "richiesta"}
        if not isinstance(req, dict):
            return {"ok": False, "error": "richiesta non valida", "code": "richiesta"}
        if req.get("token") != self.token:
            return {"ok": False, "error": "token non valido", "code": "chiave"}
        cmd = req.get("cmd", "")
        fn = getattr(self, "c_" + cmd, None)
        if fn is None:
            return {"ok": False, "error": f"comando sconosciuto: {cmd}", "code": "comando"}
        try:
            args = dict(req.get("args") or {})
            self._disegno_fermo(cmd, args)
            if cmd in PIANO_CMDS and args.get("plate") is not None:
                res = self._on_plate(cmd, fn, args.pop("plate"), args)
            else:
                if cmd in PIANO_CMDS:
                    args.pop("plate", None)
                elif cmd == "machine" and "plate" in args:
                    ref = args.pop("plate")
                    if ref is not None and args.get("action") in PIANO_MACCHINA and permesso_macchina():
                        self._activate(self._plate_index(ref))
                res = fn(**args)
            self.win.statusBar().showMessage(f"Claude: {cmd.replace('_', ' ')}", 4000)
            return {"ok": True, "result": res}
        except RemoteError as ex:
            return {"ok": False, "error": str(ex), "code": ex.codice}
        except TypeError as ex:
            return {"ok": False, "error": f"argomenti non validi per {cmd}: {ex}", "code": "argomenti"}
        except Exception as ex:  # noqa: BLE001 — l'errore torna a Claude, FreeLaserCut resta in piedi
            return {"ok": False, "error": f"{type(ex).__name__}: {ex}", "code": "interno"}

    # ------------------------------------------------------------ aiuti
    def _disegno_fermo(self, cmd, args):
        """0.25.1: RemoteError se è aperta la domanda del Contorno e il comando può cambiare il disegno o il piano."""
        if self._domanda is None or self._domanda_di != "frame" or cmd in CON_DOMANDA_LIBERI and not (
                cmd == "machine" and args.get("action") in PIANO_MACCHINA and args.get("plate") is not None):
            return
        if cmd == "plate" and args.get("action", "list") == "list" or cmd == "notes" and args.get("action", "get") == "get":
            return
        raise RemoteError("sullo schermo di FreeLaserCut è aperta la conferma del Contorno: finché la persona non "
                          "risponde il disegno non si cambia. Riprova dopo", "conferma_aperta")

    @property
    def ed(self):
        return self.win.editor

    @property
    def doc(self):
        return self.win.editor.doc

    def _find(self, ids):
        if ids is None or ids == "selection":
            sel = list(self.ed.selection)
            if not sel:
                raise RemoteError("nessuna forma selezionata: indica gli id (vedi list_shapes)")
            return sel
        if ids == "all":
            return list(self.doc.shapes)
        ids = [ids] if isinstance(ids, str) else list(ids)
        by = {s.id: s for s in self.doc.shapes}
        out = [by[i] for i in ids if i in by]
        missing = [i for i in ids if i not in by]
        if missing:
            raise RemoteError(f"forme non trovate: {missing}")
        return out

    def _desc(self, s):
        b = s.bounds()
        d = {"id": s.id, "type": s.kind, "name": s.describe(), "layer": s.layer,
             "x": round(b.left(), 3), "y": round(b.top(), 3), "width": round(b.width(), 3),
             "height": round(b.height(), 3), "center": [round(b.center().x(), 3), round(b.center().y(), 3)],
             "locked": s.locked}
        if isinstance(s, TextShape):
            d.update(text=s.text, shown_text=s.shown_text(), font=s.family, size=s.size, arc=s.arc)
        if isinstance(s, SpecialShape):
            d.update(form=s.form, param=s.param)
        if isinstance(s, GroupShape):
            d["children"] = len(s.children)
        return d

    def _where(self, d):
        """Con più piani, la risposta dice su quale piano è finita la forma."""
        if len(self.doc.plates) > 1:
            d["plate"] = self.doc.plate_name(self.doc.current)
        return d

    def _place(self, s, x=None, y=None, anchor="center"):
        """Mette la forma con il punto di ancoraggio in (x, y). anchor: center | bottom_left | top_left …"""
        b = s.path().boundingRect()
        if x is None or y is None:
            x = self.win.profile.bed_x / 2 if x is None else x
            y = self.win.profile.bed_y / 2 if y is None else y
        ax = {"left": b.left(), "right": b.right()}.get(anchor.split("_")[-1] if "_" in anchor else "", b.center().x())
        ay = {"bottom": b.top(), "top": b.bottom()}.get(anchor.split("_")[0] if "_" in anchor else "", b.center().y())
        if anchor in ("left", "right"):
            ax = b.left() if anchor == "left" else b.right()
        s.apply(QTransform.fromTranslate(x - ax, y - ay))

    def _layer(self, layer):
        if layer is None:
            return self.ed.current_layer
        layer = int(layer)
        if not 0 <= layer <= 29:
            raise RemoteError("il livello va da 0 a 29")
        return layer

    # ------------------------------------------------------------ piani di lavoro (0.23.15)
    def _plate_index(self, ref):
        """Indice del piano indicato da fuori: numero (1 = primo, come «Piano 2» sullo schermo) o nome."""
        n = len(self.doc.plates)
        names = [self.doc.plate_name(i) for i in range(n)]
        elenco = ", ".join(f"{i + 1} = «{nm}»" for i, nm in enumerate(names))
        if isinstance(ref, bool) or ref is None:
            raise RemoteError(f"plate deve essere il numero o il nome di un piano ({elenco})")
        if isinstance(ref, float) and ref == int(ref):
            ref = int(ref)
        if isinstance(ref, int):
            if not 1 <= ref <= n:
                raise RemoteError(f"il piano {ref} non c'è: i piani sono {elenco}")
            return ref - 1
        if not isinstance(ref, str) or not ref.strip():
            raise RemoteError(f"plate deve essere il numero o il nome di un piano ({elenco})")
        ref = ref.strip()
        hit = [i for i, nm in enumerate(names) if nm == ref] or [i for i, nm in enumerate(names)
                                                                 if nm.casefold() == ref.casefold()]
        if len(hit) > 1:
            raise RemoteError(f"più piani si chiamano «{ref}»: indica il numero ({elenco})")
        if hit:
            return hit[0]
        if ref.isdigit() and 1 <= int(ref) <= n:
            return int(ref) - 1
        raise RemoteError(f"il piano «{ref}» non c'è: i piani sono {elenco}")

    def _dragging(self):
        """La persona ha il mouse premuto a metà di un'azione sulla tela: il piano non si cambia sotto le sue mani."""
        from PySide6.QtWidgets import QApplication

        return QApplication.mouseButtons() != Qt.NoButton and getattr(self.ed, "_pending", None) is not None

    def _no_drag(self):
        if self._dragging():
            raise RemoteError("adesso non posso cambiare piano: sulla tela c'è un trascinamento in corso. Riprova fra poco.")

    def _activate(self, i):
        if i == self.doc.current:
            return
        self._no_drag()
        if not self.ed.set_plate(i) and self.doc.current != i:
            raise RemoteError("non sono riuscito a cambiare piano: riprova fra poco")

    def _on_plate(self, cmd, fn, ref, args):
        i = self._plate_index(ref)
        if i == self.doc.current:
            return fn(**args)
        if cmd in PIANO_LETTURA:
            if args.get("ids") in ("selection",):
                raise RemoteError("la selezione è del piano attivo: per un altro piano indica gli id o 'all'")
            was = self.doc.current
            self.doc.current = i  # sola lettura, nessun segnale: sullo schermo non cambia niente
            try:
                return fn(**args)
            finally:
                self.doc.current = was
        self._activate(i)
        return fn(**args)

    def _job_plate_index(self):
        """Il piano che il laser sta incidendo (None se non c'è un lavoro partito da un piano)."""
        uid = getattr(self.win, "_job_plate", None)
        if uid is None or not self.win.ctl.job_active:
            return None
        return self.doc.plate_index(uid)

    def _plate_desc(self, i):
        d = {"number": i + 1, "name": self.doc.plate_name(i), "shapes": len(self.doc.plates[i].shapes),
             "active": i == self.doc.current}
        if i == self._job_plate_index():
            d["engraving"] = True
        return d

    def _unique_plate_name(self, name, skip=None):
        """Da qui i nomi dei piani non si ripetono (servono a indicarli): se c'è già, si aggiunge un numero."""
        used = {self.doc.plate_name(k).casefold() for k in range(len(self.doc.plates)) if k != skip}
        out, k = name, 2
        while out.casefold() in used:
            out, k = f"{name} {k}", k + 1
        return out

    def _plate_name_arg(self, name, required=False):
        name = (name or "").strip() if isinstance(name, str) or name is None else None
        if name is None:
            raise RemoteError("name deve essere un testo")
        if not name:
            if required:
                raise RemoteError("serve name (il nome nuovo del piano)")
            return ""
        if len(name) > NOME_PIANO_MAX or "\n" in name or "\r" in name:
            raise RemoteError(f"il nome del piano è una riga sola, al massimo di {NOME_PIANO_MAX} caratteri")
        return name

    def c_plate(self, action="list", plate=None, name=None, ids=None, confirm=False, position=None):
        """action: list | new | select | rename | duplicate | delete | move (ids sul piano plate) |
        reorder (il piano plate va al posto position, 1 = primo; si annulla come dal programma).
        plate = numero (1 = primo) o nome. Creare, rinominare ed eliminare un piano non passano dall'annulla (come
        dal programma): per questo eliminare un piano con delle forme chiede confirm=true."""
        ed, doc = self.ed, self.doc
        a = str(action or "list").lower()
        if a == "list":
            pass
        elif a == "new":
            nm = self._plate_name_arg(name)
            self._no_drag()
            i = ed.add_plate()
            if nm:
                ed.rename_plate(i, self._unique_plate_name(nm, skip=i))
        elif a == "select":
            if plate is None:
                raise RemoteError("serve plate (numero o nome del piano)")
            self._activate(self._plate_index(plate))
        elif a == "rename":
            i = doc.current if plate is None else self._plate_index(plate)
            ed.rename_plate(i, self._unique_plate_name(self._plate_name_arg(name, required=True), skip=i))
        elif a == "duplicate":
            i = doc.current if plate is None else self._plate_index(plate)
            nm = self._plate_name_arg(name)
            self._no_drag()
            k = ed.duplicate_plate(i)
            if k is None:
                raise RemoteError("non sono riuscito a duplicare il piano")
            if nm:
                ed.rename_plate(k, self._unique_plate_name(nm, skip=k))
        elif a == "delete":
            if plate is None:
                raise RemoteError("serve plate: per eliminare un piano va indicato (numero o nome)")
            i = self._plate_index(plate)
            if len(doc.plates) < 2:
                raise RemoteError("è l'unico piano del progetto: non si elimina")
            if i == self._job_plate_index():
                raise RemoteError(f"«{doc.plate_name(i)}» è in incisione: si può eliminare quando il lavoro è finito")
            n = len(doc.plates[i].shapes)
            if n and confirm is not True:
                raise RemoteError(f"«{doc.plate_name(i)}» ha {n} oggetti ed eliminarlo non si può annullare: chiedi "
                                  "conferma alla persona e ripeti con confirm=true")
            was = doc.plate_name(i)
            if i == doc.current:
                self._no_drag()
            if not ed.remove_plate(i):
                raise RemoteError("non sono riuscito a eliminare il piano")
            return {"deleted": was, "shapes_deleted": n, **self._plates_list()}
        elif a == "move":
            if plate is None:
                raise RemoteError("serve plate (il piano di arrivo)")
            i = self._plate_index(plate)
            if i == doc.current:
                raise RemoteError("le forme sono già su questo piano: «move» le porta dal piano attivo a un altro")
            n = ed.move_to_plate(self._find(ids), i)
            if not n:
                raise RemoteError("nessuna forma spostata")
            return {"moved": n, "to": doc.plate_name(i), **self._plates_list()}
        elif a == "reorder":  # 0.25.1: come trascinare la linguetta
            if plate is None:
                raise RemoteError("serve plate (il piano da spostare)")
            i, n = self._plate_index(plate), len(doc.plates)
            if isinstance(position, bool) or not isinstance(position, int) or not 1 <= position <= n:
                raise RemoteError(f"serve position: il posto nuovo del piano, un numero intero da 1 a {n}")
            self._no_drag()
            ed.move_plate(i, position - 1)
        else:
            raise RemoteError("action deve essere list, new, select, rename, duplicate, delete, move o reorder")
        return self._plates_list()

    def _plates_list(self):
        return {"active": self.doc.current + 1, "plates": [self._plate_desc(i) for i in range(len(self.doc.plates))]}

    # ------------------------------------------------------------ note del progetto (0.23.15)
    def c_notes(self, action="get", text=None, replace=False):
        """Note del progetto (una sola per tutto il progetto, mai incise). action: get | set | append.
        set sopra una nota già scritta chiede replace=true e restituisce il testo di prima."""
        from .core.document import NOTES_MAX

        doc = self.doc
        old = getattr(doc, "notes", "") or ""
        a = str(action or "get").lower()
        if a == "get":
            return {"text": old, "chars": len(old), "max_chars": NOTES_MAX}
        if a not in ("set", "append"):
            raise RemoteError("action deve essere get, set o append")
        if not isinstance(text, str):
            raise RemoteError("serve text")
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        if a == "append":
            if not text.strip():
                raise RemoteError("text è vuoto")
            new = old + ("" if not old or old.endswith("\n") else "\n") + text
        else:
            if old.strip() and replace is not True:
                raise RemoteError(f"il progetto ha già delle note ({len(old)} caratteri): usa action=append per "
                                  "aggiungere in fondo, oppure replace=true per sostituirle")
            new = text
        if len(new) > NOTES_MAX:
            raise RemoteError(f"le note arrivano al massimo a {NOTES_MAX} caratteri (così sarebbero {len(new)})")
        self._write_notes(new)
        out = {"chars": len(new), "max_chars": NOTES_MAX}
        if a == "set" and old:
            out["previous"] = old
        return out

    def _write_notes(self, new):
        doc = self.doc
        if new == (getattr(doc, "notes", "") or ""):
            return
        nt = getattr(self.win, "notes_tab", None)
        if nt is not None:
            from PySide6.QtGui import QTextCursor

            nt.sync()
            cur = QTextCursor(nt.edit.document())  # come una modifica a mano: Ctrl+Z nel foglietto la annulla
            cur.beginEditBlock()
            cur.select(QTextCursor.SelectionType.Document)
            cur.insertText(new)
            cur.endEditBlock()
        if (getattr(doc, "notes", "") or "") != new:  # senza il foglietto, o se il foglietto non l'ha scritta
            doc.notes = new
            self.ed.dirty = True
            if hasattr(self.win, "_update_title"):
                self.win._update_title()
            if nt is not None:
                nt._doc = None
                nt.sync()

    # ------------------------------------------------------------ lettura
    def c_status(self):
        p = self.win.profile
        ctl = self.win.ctl
        st = ctl.last_status or {}
        return {"document": self.doc.name, "shapes": len(self.doc.shapes), "selection": [s.id for s in self.ed.selection],
                # piani di lavoro: forme, selezione e lavori sono quelli del piano attivo
                "plate": self.doc.plate_name(self.doc.current),
                "plates": [self.doc.plate_name(i) for i in range(len(self.doc.plates))],
                "plate_number": self.doc.current + 1, "notes_chars": len(getattr(self.doc, "notes", "") or ""),
                "bed_mm": [p.bed_x, p.bed_y], "units": "mm, origine in basso a sinistra (davanti a sinistra), Y verso l'alto",
                "machine": {"connected": ctl.connected, "state": st.get("state"), "homed": ctl.homed,
                            "commands_allowed": permesso_macchina(),
                            "head_bed_mm": (lambda h: [round(h.x(), 2), round(h.y(), 2)] if h is not None else None)(
                                self.win.canvas.head_pos())},
                "layers": self.c_list_layers(), "undo": self.ed.undo_label()}

    def c_list_shapes(self):
        return [self._desc(s) for s in self.doc.shapes]

    def c_list_layers(self):
        out = []
        for cs in self.doc.used_layers():
            out.append({"index": cs.index, "name": cs.label(), "color": LAYER_COLORS[cs.index % 30], "mode": cs.mode,
                        "speed_mm_min": cs.speed, "power_max_pct": cs.power_max, "power_min_pct": cs.power_min,
                        "passes": cs.passes, "air": cs.air, "output": cs.output, "interval_mm": cs.interval,
                        "dpi": cs.dpi, "dither": cs.dither, "priority": cs.priority})
        return out

    def c_snapshot(self, width=900, ids=None):
        """Immagine PNG del disegno (piano + forme con i colori dei livelli)."""
        shapes = self._find(ids) if ids else list(self.doc.shapes)
        p = self.win.profile
        rect = QRectF(0, 0, p.bed_x, p.bed_y)
        if shapes:
            rect = ops.union_bounds(shapes).adjusted(-5, -5, 5, 5) if ids else rect.united(ops.union_bounds(shapes))
        width = int(max(200, min(1600, width)))
        k = width / max(rect.width(), 1e-6)
        h = int(max(100, rect.height() * k))
        img = QImage(width, h, QImage.Format_RGB32)
        img.fill(QColor("#FFFFFF"))
        q = QPainter(img)
        q.setRenderHint(QPainter.Antialiasing)
        q.setTransform(QTransform.fromTranslate(-rect.left(), -rect.bottom()) * QTransform.fromScale(k, -k))
        pen = QPen(QColor("#C8CFDB"))
        pen.setCosmetic(True)
        q.setPen(pen)
        q.drawRect(QRectF(0, 0, p.bed_x, p.bed_y))
        for s in shapes:
            for leaf, tf in s.leaves():
                if leaf.hidden:
                    continue
                if isinstance(leaf, ImageShape):
                    pil = self.doc.images.get(leaf.image_id)
                    if pil is not None:
                        from PIL.ImageQt import ImageQt

                        from .core import photo_clip

                        pil = photo_clip.clipped_image(pil, leaf)  # 0.20.3: foto ritagliata con una forma
                        qi = QImage(ImageQt(pil.convert("RGBA")))
                        q.save()
                        q.setTransform(QTransform.fromScale(1, -1) * QTransform.fromTranslate(0, leaf.h) * tf
                                       * QTransform.fromTranslate(-rect.left(), -rect.bottom()) * QTransform.fromScale(k, -k))
                        q.drawImage(QRectF(0, 0, leaf.w, leaf.h), qi)
                        q.restore()
                    continue
                pen = QPen(QColor(LAYER_COLORS[leaf.layer % 30] if leaf.layer < 30 else "#888888"))
                pen.setCosmetic(True)
                pen.setWidthF(1.4)
                q.setPen(pen)
                q.drawPath(tf.map(leaf.local_path()))
        q.end()
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.WriteOnly)
        img.save(buf, "PNG")
        return {"png_base64": base64.b64encode(bytes(ba)).decode("ascii"), "width": width, "height": h,
                "area_mm": [round(rect.left(), 1), round(rect.top(), 1), round(rect.width(), 1), round(rect.height(), 1)]}

    # ------------------------------------------------------------ creazione
    def c_add_shape(self, type, width=30.0, height=None, x=None, y=None, anchor="center", layer=None, corner_radius=0.0,
                    sides=6, points=5, ratio=0.5, form=None, param=None, svg_path=None, rotation=0.0):
        """type: rect | ellipse | circle | polygon | star | special | path. Misure in mm."""
        height = width if height is None else height
        lay = self._layer(layer)
        t = type.lower()
        if t == "rect":
            s = RectShape(width, height, corner_radius, layer=lay)
        elif t in ("ellipse", "circle"):
            s = EllipseShape(width, height if t == "ellipse" else width, layer=lay)
        elif t == "polygon":
            s = PolygonShape(width, height, int(sides), 0.0, layer=lay)
        elif t == "star":
            s = PolygonShape(width, height, int(points), float(ratio), layer=lay)
        elif t == "special":
            if form not in shapes_lib.SHAPES:
                raise RemoteError(f"form deve essere una di: {', '.join(shapes_lib.SHAPES)}")
            s = SpecialShape(form, width, height, param, layer=lay)
        elif t == "path":
            if not svg_path:
                raise RemoteError("serve svg_path (attributo d di un tracciato SVG, in mm, convenzione SVG con Y in giù)")
            import svgelements as se

            from .core.io_formats import _svgpath_to_qpath

            qp = _svgpath_to_qpath(se.Path(svg_path), 1.0)
            s = PathShape(qp, layer=lay)
        else:
            raise RemoteError("type deve essere rect, ellipse, circle, polygon, star, special o path")
        if rotation:
            s.apply(QTransform().rotate(rotation))
        self._place(s, x, y, anchor)
        self.ed.add([s], "Claude: forma")
        return self._where(self._desc(s))

    def c_add_text(self, text, x=None, y=None, size=10.0, font="Arial", layer=None, bold=False, italic=False,
                   align="center", arc=0.0, anchor="center", letter_spacing=0.0, upper=False, weld=False):
        """size = altezza delle maiuscole in mm. font: nome di sistema oppure 'futural' (linea singola)…"""
        from .core import text as textmod

        fam = font
        if not textmod.is_single_line(font):
            from PySide6.QtGui import QFontDatabase

            fams = {f.lower(): f for f in QFontDatabase.families()}
            fam = fams.get(font.lower(), font)
        s = TextShape(text, fam, float(size), self._layer(layer), bold=bold, italic=italic, align=align, arc=arc,
                      letter_spacing=letter_spacing, upper=upper, weld=weld)
        self._place(s, x, y, anchor)
        self.ed.add([s], "Claude: testo")
        return self._where(self._desc(s))

    def c_list_forms(self):
        return {k: {"name": v[0], "param": v[1], "min": v[2], "max": v[3], "default": v[4]} for k, v in shapes_lib.SHAPES.items()}

    def c_list_fonts(self, query=""):
        from PySide6.QtGui import QFontDatabase

        from .core import text as textmod

        single = [{"font": k, "name": v} for k, v in textmod.SINGLE_LINE_FONTS.items()]
        sysf = [f for f in QFontDatabase.families() if query.lower() in f.lower()][:200]
        return {"single_line": single, "system": sysf}

    # ------------------------------------------------------------ modifica
    def c_select(self, ids="all"):
        self.ed.select(self._find(ids))
        return [s.id for s in self.ed.selection]

    def c_delete(self, ids):
        sel = self._find(ids)
        self.ed.select(sel)
        self.ed.delete()
        return {"deleted": len(sel)}

    def c_transform(self, ids=None, dx=0.0, dy=0.0, x=None, y=None, width=None, height=None, keep_ratio=True,
                    rotate=0.0, scale=None, anchor="center"):
        """Sposta (dx, dy o posizione x, y del punto anchor), ridimensiona (width/height o scale) e ruota (gradi)."""
        shapes = self._find(ids)
        for s in shapes:
            if s.locked:
                raise RemoteError(f"la forma {s.id} è bloccata")
        b = ops.union_bounds(shapes)
        c = b.center()
        tf = QTransform()
        sx = sy = 1.0
        if scale:
            sx = sy = float(scale)
        if width:
            sx = float(width) / max(b.width(), 1e-9)
            sy = sx if keep_ratio and not height else sy
        if height:
            sy = float(height) / max(b.height(), 1e-9)
            sx = sy if keep_ratio and not width else sx
        if sx != 1 or sy != 1:
            tf = tf * ops.about(QTransform.fromScale(sx, sy), c.x(), c.y())
        if rotate:
            tf = tf * ops.about(QTransform().rotate(rotate), c.x(), c.y())
        if tf != QTransform():
            self.ed.transform(tf, "Claude: trasforma", shapes)
        if x is not None or y is not None:
            b = ops.union_bounds(shapes)
            ax = {"left": b.left(), "right": b.right()}
            ay = {"bottom": b.top(), "top": b.bottom()}
            parts = anchor.split("_")
            px = next((ax[p] for p in parts if p in ax), b.center().x())
            py = next((ay[p] for p in parts if p in ay), b.center().y())
            dx = (x - px) if x is not None else 0.0
            dy = (y - py) if y is not None else 0.0
        if dx or dy:
            self.ed.transform(QTransform.fromTranslate(dx, dy), "Claude: sposta", shapes)
        return [self._desc(s) for s in shapes]

    def c_set_text(self, id, text=None, size=None, font=None, arc=None, bold=None, italic=None, align=None):
        s = self._find(id)[0]
        if not isinstance(s, TextShape):
            raise RemoteError("non è un testo")
        kw = {k: v for k, v in dict(text=text, size=size, family=font, arc=arc, bold=bold, italic=italic,
                                     align=align).items() if v is not None}
        self.ed.modify(s, "Claude: testo", **kw)
        return self._desc(s)

    def c_set_shape_layer(self, ids, layer):
        self.ed.select(self._find(ids))
        self.ed.set_layer(self._layer(layer))
        return [self._desc(s) for s in self.ed.selection]

    def c_arrange(self, action, ids=None, value=None):
        """action: group | ungroup | weld | union | difference | intersection | xor | align_left/right/top/bottom/
        hcenter/vcenter/center | distribute_h | distribute_v | flip_h | flip_v | to_path | break_apart |
        lock | unlock | duplicate | bring_front | send_back | center_on_bed"""
        self.ed.select(self._find(ids))
        e = self.ed
        a = action
        simple = {"group": e.group, "ungroup": e.ungroup, "weld": e.weld, "to_path": e.convert_to_path,
                  "break_apart": e.break_apart, "duplicate": e.duplicate, "flip_h": lambda: e.flip(True),
                  "flip_v": lambda: e.flip(False), "lock": lambda: e.lock(True), "unlock": lambda: e.lock(False),
                  "bring_front": lambda: e.order("front"), "send_back": lambda: e.order("back"),
                  "distribute_h": lambda: e.distribute("h", "gap"), "distribute_v": lambda: e.distribute("v", "gap")}
        if a in simple:
            simple[a]()
        elif a in ("union", "difference", "intersection", "xor"):
            e.boolean(a)
        elif a.startswith("align_"):
            e.align(a[6:])
        elif a == "center_on_bed":
            p = self.win.profile
            e.move_to(4, QRectF(0, 0, p.bed_x, p.bed_y))
        else:
            raise RemoteError(f"azione sconosciuta: {a}")
        return [self._desc(s) for s in e.selection]

    def c_offset(self, distance, ids=None, direction="out", corner="round", keep_original=True):
        self.ed.select(self._find(ids))
        self.ed.offset(float(distance), direction, corner, keep_original)
        return [self._desc(s) for s in self.ed.selection]

    def c_array(self, kind="grid", ids=None, cols=2, rows=1, gap_x=5.0, gap_y=5.0, count=6, center=None, angle=360.0):
        """kind grid: cols × rows con spazi gap_x/gap_y (mm). kind circular: count copie attorno a center [x, y]."""
        self.ed.select(self._find(ids))
        if kind == "grid":
            self.ed.grid_array(int(cols), int(rows), float(gap_x), float(gap_y))
        else:
            b = self.ed.selection_bounds()
            c = center or [b.center().x(), b.bottom() + b.height()]
            self.ed.circular_array(int(count), (float(c[0]), float(c[1])), 0.0, float(angle))
        return {"selected": len(self.ed.selection)}

    def c_undo(self):
        self.ed.undo()
        return self.ed.undo_label()

    def c_redo(self):
        self.ed.redo()
        return self.ed.redo_label()

    # ------------------------------------------------------------ livelli e materiali
    def c_set_layer(self, index, mode=None, speed_mm_min=None, power_max_pct=None, power_min_pct=None, passes=None,
                    air=None, output=None, interval_mm=None, dpi=None, dither=None, name=None, crosshatch=None,
                    angle=None, kerf_mm=None):
        idx = self._layer(index)
        cs = self.doc.layer(idx)
        if mode is not None and mode not in MODES:
            raise RemoteError(f"mode: {', '.join(MODES)}")
        if power_max_pct is not None and not 0 <= power_max_pct <= 100:
            raise RemoteError("potenza tra 0 e 100%")
        # 0.23.7: anche gli altri numeri si controllano qui, come fa il pannello dei livelli. Prima passavano così
        # com'erano: un intervallo a zero bloccava la preparazione del lavoro, una velocità a zero la fermava la scheda
        if power_min_pct is not None and not 0 <= power_min_pct <= 100:
            raise RemoteError("potenza minima tra 0 e 100%")
        if speed_mm_min is not None and not 1 <= speed_mm_min <= 1_000_000:
            raise RemoteError("velocità da 1 mm/min in su")
        if passes is not None and (isinstance(passes, bool) or int(passes) != passes or not 1 <= passes <= 100):
            raise RemoteError("passate: numero intero tra 1 e 100")
        if interval_mm is not None and not 0.01 <= interval_mm <= 5:
            raise RemoteError("intervallo tra 0,01 e 5 mm")
        if dpi is not None and not 25 <= dpi <= 1000:
            raise RemoteError("dpi tra 25 e 1000")
        if kerf_mm is not None and not -5 <= kerf_mm <= 5:
            raise RemoteError("kerf tra -5 e 5 mm")
        if angle is not None and not -360 <= angle <= 360:
            raise RemoteError("angolo tra -360 e 360 gradi")
        if passes is not None:
            passes = int(passes)
        vals = dict(mode=mode, speed=speed_mm_min, power_max=power_max_pct, power_min=power_min_pct, passes=passes,
                    air=air, output=output, interval=interval_mm, dpi=dpi, dither=dither, name=name,
                    crosshatch=crosshatch, angle=angle, kerf=kerf_mm)
        vals = {k: v for k, v in vals.items() if v is not None}

        def do():
            for k, v in vals.items():
                setattr(cs, k, v)
            cs.clean()
        self.ed.run("Claude: livello", do)
        return [l for l in self.c_list_layers() if l["index"] == idx]

    def _material_ratio(self):
        """0.19.2: i valori della tabella adattati alla potenza del laser attivo, come nella finestra Libreria."""
        fn = getattr(self.win, "material_ratio", None)
        return fn() if fn is not None else None

    def _material_reference(self):
        """0.23.12: la macchina attiva è quella della tabella di base (per le voci di altre tabelle: betulla)."""
        fn = getattr(self.win, "material_reference", None)
        return bool(fn()) if fn is not None else False

    def _material_model(self):
        prof = getattr(self.win, "profile", None)
        return getattr(prof, "model", None)

    def c_list_materials(self, query=""):
        q = query.lower().split()
        out = []
        for m in materials.library(self._material_ratio(), self._material_model(), self._material_reference()):
            hay = f"{m.name} {m.operation} {m.thickness:g}".lower()
            if all(t in hay for t in q):
                out.append({"name": m.name, "operation": m.operation, "thickness_mm": m.thickness, "power_pct": m.power,
                            "speed_mm_min": m.speed, "passes": m.passes, "defocus_mm": m.defocus, "note": m.note,
                            "source": m.source})
        return out

    def c_apply_material(self, layer, name, operation=None, thickness_mm=None):
        lib = materials.library(self._material_ratio(), self._material_model(), self._material_reference())
        cands = [m for m in lib if name.lower() in m.name.lower()
                 and (operation is None or m.operation == operation)
                 and (thickness_mm is None or abs(m.thickness - float(thickness_mm)) < 0.01)]
        if not cands:
            raise RemoteError("materiale non trovato: usa list_materials")
        m = cands[0]
        cs = self.doc.layer(self._layer(layer))
        self.ed.run(f"Claude: materiale {m.name}", materials.apply_to_layer, m, cs)
        return {"applied": f"{m.name} {m.label()}", "settings": m.summary()}

    def c_set_variables(self, serial=None, step=None, pad=None, auto=None, csv_path=None):
        if csv_path:
            variables.load_csv(csv_path)
        for k, v in dict(serial=serial, step=step, pad=pad, auto=auto).items():
            if v is not None:
                variables.STATE[k] = v
        variables.changed()
        return {k: v for k, v in variables.STATE.items() if k != "rows"} | {"csv_rows": len(variables.STATE["rows"])}

    # ------------------------------------------------------------ file
    def c_import_file(self, path, x=None, y=None, more_paths=None, mirror=None, negative=None):
        """more_paths, mirror, negative: solo per i circuiti stampati (Gerber/Excellon), 0.18.3. I file della stessa
        basetta vanno passati insieme, così restano a registro; da qui non si apre mai la finestra delle scelte."""
        from .core import gerber, io_formats

        paths = [path] + [p for p in (more_paths or []) if p]
        for p in paths:
            if not os.path.exists(p):
                raise RemoteError(f"file non trovato: {p}")
        n0 = len(self.doc.shapes)
        at = QPointF(x, y) if x is not None and y is not None else None
        pcb = any(io_formats.is_gerber(p) for p in paths)
        self.win.gerber_last = None
        self.win.import_files(paths, at=at, gerber_opts=gerber.Options(mirror=mirror, negative=negative) if pcb else None)
        out = [self._desc(s) for s in self.doc.shapes[n0:]]
        board = getattr(self.win, "gerber_last", None)
        if pcb and board is not None:
            w, h = board.size
            return {"shapes": out, "pcb": {"width_mm": round(w, 3), "height_mm": round(h, 3), "mirrored": board.mirrored,
                                           "negative": board.negative, "frame": board.frame,
                                           "two_sided": board.two_sided,
                                           "plates": dict(zip(("top", "bottom"), self.win.gerber_plates))
                                           if getattr(self.win, "gerber_plates", None) else None,
                                           "layers": [{"role": ly.role, "file": ly.name, "kind": ly.kind, "side": ly.side,
                                                       "area_mm2": round(ly.area, 2)} for ly in board.layers],
                                           "warnings": board.warnings,
                                           "not_imported": [f"{n}: {e}" for n, e in getattr(self.win, "gerber_errors", [])]}}
        return out

    def c_open_project(self, path):
        if not os.path.exists(path):
            raise RemoteError(f"file non trovato: {path}")
        if self.ed.dirty and self.doc.all_shapes():  # anche gli altri piani di lavoro
            raise RemoteError("il progetto aperto ha modifiche non salvate: salvalo prima (save_project) "
                              "o chiedi all'utente")
        self.ed.dirty = False
        self.win.file_open(path)
        return self.c_status()

    def c_save_project(self, path=None):
        if path:
            if not path.lower().endswith(".flcut"):
                path = (path[:-5] if path.lower().endswith(".fbrn") else path) + ".flcut"
            self.doc.save(path)
            self.ed.dirty = False
            self.win._add_recent(path)
            self.win._update_title()
            return {"saved": path}
        if not self.doc.path:
            raise RemoteError("il progetto non ha ancora un nome: passa path")
        self.doc.save(self.doc.path)
        self.ed.dirty = False
        self.win._update_title()
        return {"saved": self.doc.path}

    def c_new_project(self):
        if self.ed.dirty and self.doc.all_shapes():  # anche gli altri piani di lavoro
            raise RemoteError("ci sono modifiche non salvate: salva prima o chiedi all'utente")
        from .core.document import Document

        variables.from_dict(None)
        self.ed.set_document(Document())
        self.win._update_title()
        return self.c_status()

    def c_trace_image(self, id, mode="outline", threshold=None, detail=0.6, smooth=0.5, min_size_mm=0.3, layer=None,
                      keep_image=True):
        from .core import imaging, trace

        img = self._find(id)[0]
        if not isinstance(img, ImageShape):
            raise RemoteError("non è un'immagine")
        pil = self.doc.images.get(img.image_id)
        dark = imaging.adjust_alpha(imaging.to_dark(pil), imaging.alpha_of(pil), img.brightness, img.contrast, img.gamma)
        path, info = trace.trace(dark, img.w, img.h, mode, threshold, False, detail, smooth, min_size_mm)
        ps = PathShape(path, self._layer(layer if layer is not None else 1))
        ps.set_transform(img.tf)
        if keep_image:
            self.ed.add(ps, "Claude: vettorizza")
        else:
            self.ed.replace([img], [ps], "Claude: vettorizza")
        return self._desc(ps) | info

    # ------------------------------------------------------------ camera
    def c_camera(self, action="snapshot", rectified=False, width=1000, method="target", index=None):
        """action: snapshot (foto attuale; rectified=True = raddrizzata sul piano) | status | calibrate
        (apre la procedura sullo schermo: le conferme le dà l'utente)."""
        panel = getattr(self.win, "camera", None)
        if panel is None:
            raise RemoteError("pannello Camera non disponibile")
        if action == "list":
            items = [{"index": panel.combo.itemData(i), "label": panel.combo.itemText(i)}
                     for i in range(panel.combo.count()) if panel.combo.itemData(i) is not None]
            if not items:
                panel.search()
            return {"cameras": items, "note": "ricerca avviata, riprova fra qualche secondo" if not items else ""}
        if action == "open":
            if index is None:
                raise RemoteError("serve index (vedi action=list)")
            i = panel.combo.findData(int(index))
            if i < 0:
                raise RemoteError("camera non trovata: usa action=list")
            panel.combo.setCurrentIndex(i)
            panel.on_select(i)
            return {"camera_open": panel.src is not None}
        src = panel.src
        if action == "status":
            m = panel.model
            return {"camera_open": src is not None, "frame_size": list(src.size) if src is not None else None,
                    "calibrated": m is not None,
                    "precision_mm": None if m is None else m.rms_mm,
                    "visible_area_mm": None if m is None or m.valid is None else [round(v, 1) for v in m.valid],
                    "method": (panel.saved or {}).get("method") if m is not None else None,
                    "calibration_running": panel.autocam is not None,
                    "progress": f"{panel.cal_bar.value()}/{panel.cal_bar.maximum()}" if panel.cal_bar.isVisible() else None,
                    "message": panel.cal_text.text() or panel.state.text()}
        if src is None:
            raise RemoteError("nessuna camera aperta: scegline una nella scheda Camera")
        if action == "calibrate":
            if not permesso_macchina():  # 0.25.0: muove la testa e accende il laser, come i comandi della macchina
                raise RemoteError(
                    "la calibrazione muove la macchina e non è permessa: la persona accende in FreeLaserCut, Aiuto → "
                    "Collega a Claude (MCP) → «Permetti anche i comandi della macchina»", "permesso_macchina")
            idx = panel.method.findData(method)
            if idx >= 0:
                panel.method.setCurrentIndex(idx)
            QTimer.singleShot(100, panel.calibrate)
            return {"status": "procedura aperta sullo schermo: l'utente deve confermare (cartone, occhiali, aspirazione)"}
        if action != "snapshot":
            raise RemoteError("action: snapshot | status | calibrate")
        frame = src.get(after=0, timeout=3)
        if frame is None:
            raise RemoteError("la camera non manda immagini")
        if rectified:
            if panel.model is None:
                raise RemoteError("camera non ancora calibrata")
            if tuple(panel.model.frame_size) != (frame.shape[1], frame.shape[0]):  # 1.0
                raise RemoteError("la calibrazione è fatta a un'altra risoluzione della camera: va rifatta")
            frame = panel.modello_ora().rectify(frame, 2.0)
        import cv2

        h, w = frame.shape[:2]
        width = int(max(200, min(1600, width)))
        if w > width:
            frame = cv2.resize(frame, (width, int(h * width / w)), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".png", frame)
        return {"png_base64": base64.b64encode(buf.tobytes()).decode("ascii"), "width": frame.shape[1],
                "height": frame.shape[0], "original_size": [w, h], "rectified": bool(rectified)}

    # ------------------------------------------------------------ lavoro e macchina
    def c_estimate_job(self, only_selection=False):
        self.win.laser.only_sel.setChecked(bool(only_selection))
        job = self.win.build_job(show=True)
        if job is None:
            raise RemoteError("non riesco a preparare il lavoro (vedi lo schermo)")
        b = job.bounds
        return {"seconds": round(job.seconds), "lines": len(job.lines),
                "bounds_mm": [round(b.left(), 2), round(b.top(), 2), round(b.width(), 2), round(b.height(), 2)] if b else None,
                "warnings": job.warnings,
                "layers": [{"name": l.name, "mode": l.mode, "items": l.items, "cut_m": round(l.cut_mm / 1000, 3)} for l in job.layers]}

    def c_save_gcode(self, path, only_selection=False):
        self.win.laser.only_sel.setChecked(bool(only_selection))
        job = self.win.build_job(show=True)
        if job is None or not job.lines:
            raise RemoteError("lavoro vuoto")
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(job.lines) + "\n")
        return {"saved": path, "lines": len(job.lines), "seconds": round(job.seconds)}

    def c_machine(self, action, x=None, y=None, laser=False, feed=3000.0):
        """0.25.0: il permesso e la conferma, poi il comando (_macchina)."""
        if action not in MACCHINA_LIBERE | MACCHINA_CON_PERMESSO | MACCHINA_CON_CONFERMA:
            raise RemoteError(f"azione sconosciuta: {action}", "azione")
        if action in MACCHINA_LIBERE:
            return self._macchina(action, x, y, laser, feed)
        if not permesso_macchina():
            raise RemoteError(
                "i comandi della macchina non sono permessi: la persona li accende in FreeLaserCut, Aiuto → Collega a "
                "Claude (MCP) → «Permetti anche i comandi della macchina». Leggere, mettere in pausa e fermare si può "
                "sempre", "permesso_macchina")
        if action in MACCHINA_CON_PERMESSO:
            return self._macchina(action, x, y, laser, feed)
        # numeri strani si rifiutano prima di chiedere qualcosa alla persona
        if action == "goto":
            try:
                x, y = float(x), float(y)
            except (TypeError, ValueError):
                raise RemoteError("goto vuole x e y in mm", "argomenti") from None
            if not (math.isfinite(x) and math.isfinite(y)):
                raise RemoteError("goto vuole x e y in mm", "argomenti")
        if action == "setting":
            x, y = self._impostazione(x, y)
        if action != "setting" and not self.win.ctl.connected:
            raise RemoteError("la macchina non è connessa: usa machine(action='connect')", "non_connessa")
        if self.fiducia() and action not in MACCHINA_SEMPRE_CHIEDI:
            return self._macchina(action, x, y, laser, feed)
        return self._chiedi(action, x, y, laser, feed)

    def fiducia(self):
        """La persona ha detto «Consenti per 10 minuti» e i dieci minuti non sono passati."""
        return time.monotonic() < self._fiducia_fino

    def _frase(self, action, x, y, laser):
        if action == "goto":
            return tr("spostare la testa a X {0}, Y {1} mm", f"{x:g}", f"{y:g}")
        if action == "setting":
            return tr("cambiare l'impostazione {0} della scheda in {1}", f"${x}", f"{y:g}")
        if action == "frame":
            return tr("fare il Contorno con il puntino acceso") if laser else tr("fare il Contorno")
        return {"home": tr("fare l'homing"), "unlock": tr("sbloccare la scheda"),
                "resume": tr("riprendere il lavoro in pausa: il laser si riaccende"),
                "air_on": tr("accendere l'aria")}[action]

    def _chiedi(self, action, x, y, laser, feed):
        """La domanda sullo schermo. Non aspetta la risposta: il comando parte dopo il sì, se allora si può ancora."""
        from PySide6.QtWidgets import QMessageBox

        if self._domanda is not None:
            raise RemoteError("c'è già una conferma aperta sullo schermo di FreeLaserCut: aspetta la risposta",
                              "conferma_aperta")
        box = QMessageBox(QMessageBox.Question, tr("Claude chiede di muovere la macchina"),
                          tr("Claude chiede di {0}.\n\nControlla che il piano sia libero e che nessuno abbia le mani "
                             "nella macchina.", self._frase(action, x, y, laser)), QMessageBox.NoButton, self.win)
        una = box.addButton(tr("Consenti"), QMessageBox.AcceptRole)
        dieci = (None if action in MACCHINA_SEMPRE_CHIEDI
                 else box.addButton(tr("Consenti per 10 minuti"), QMessageBox.AcceptRole))
        no = box.addButton(tr("No"), QMessageBox.RejectRole)
        box.setDefaultButton(no)
        box.setEscapeButton(no)
        piano = (self.doc, self.doc.current)  # il Contorno vale per il piano che la persona vede mentre dice di sì
        chiave = self.token  # se nel frattempo il collegamento viene spento la chiave cambia: il sì non vale più
        self._domanda, self._domanda_di = box, action
        scadenza = QTimer(box)
        scadenza.setSingleShot(True)
        scadenza.timeout.connect(box.reject)
        scadenza.start(CONFERMA_S * 1000)

        def risposta(*_):
            premuto = box.clickedButton()
            self._domanda = None
            box.deleteLater()
            if premuto is None or premuto not in (una, dieci) or chiave != self.token or not permesso_macchina():
                self._cons("!", f"{action}: non consentito")
                return
            if action == "frame" and piano != (self.doc, self.doc.current):
                self._cons("!", "frame: nel frattempo il piano è cambiato")
                return
            if premuto is dieci:
                self._fiducia_fino = time.monotonic() + FIDUCIA_S
            try:
                self._macchina(action, x, y, laser, feed)
            except Exception as ex:  # noqa: BLE001 — la macchina è cambiata mentre la persona leggeva: si dice e basta
                self._cons("!", f"{action}: {ex}")
                self.win.statusBar().showMessage(str(ex), 6000)

        box.finished.connect(risposta)
        box.open()
        return {"status": "conferma richiesta sullo schermo di FreeLaserCut: il comando parte solo se la persona dice "
                          "di sì entro un minuto. Controlla l'esito con flc_status o action=console", "action": action}

    IMPOSTAZIONI = {27: (0.5, 10.0), 24: (25, 2000), 25: (200, 6000), 1: (0, 255)}

    def _impostazione(self, x, y):
        """Numero e valore di un'impostazione che si può cambiare da fuori, oppure RemoteError. Solo numeri interi
        dell'elenco e valori nei limiti: si controlla prima di chiedere qualcosa alla persona e di nuovo prima di scrivere."""
        try:
            n, v = float(x), float(y)
        except (TypeError, ValueError):
            n = v = float("nan")
        lim = self.IMPOSTAZIONI.get(int(n)) if math.isfinite(n) and n == int(n) else None
        strano = isinstance(x, bool) or isinstance(y, bool) or not math.isfinite(v)
        if lim is None or strano or not lim[0] <= v <= lim[1]:
            raise RemoteError(f"impostazione non consentita da remoto (consentite: {sorted(self.IMPOSTAZIONI)})",
                              "argomenti")
        return int(n), v

    def _macchina(self, action, x=None, y=None, laser=False, feed=3000.0):
        """action: setting (x = numero, y = valore; solo $27 ritorno dopo homing, $24/$25 velocità homing, $1) |
        console (ultime righe con la scheda) | connect | disconnect | home | unlock | goto (x, y in mm sul piano) | frame (laser=True per il puntino) |
        pause | resume | stop | air_on | air_off | start_job (apre la conferma sullo schermo: NON parte da solo)"""
        w, ctl = self.win, self.win.ctl
        if action == "setting":
            # solo impostazioni che non possono far partire il laser o rompere la meccanica
            n, y = self._impostazione(x, y)
            if ctl.job_active:
                raise RemoteError("c'è un lavoro in corso")
            ctl.write_setting(n, f"{float(y):g}")
            QTimer.singleShot(400, lambda: ctl.send_line("$$"))
            return {"written": f"${n}={float(y):g}", "note": "rileggo le impostazioni ($$): verifica con action=console"}
        if action == "console":
            return [f"{t} {d} {l}" for t, d, l in list(self.console)[-60:]]
        if action == "connect":
            if not ctl.connected:
                w.toggle_connection()
            return {"connected": ctl.connected}
        if action == "disconnect":
            if ctl.connected and not ctl.job_active:
                w.toggle_connection()
            return {"connected": ctl.connected}
        if not ctl.connected:
            raise RemoteError("la macchina non è connessa: usa machine(action='connect')")
        if action == "stop":
            ctl.stop_job()
        elif action == "pause":
            ctl.feed_hold()
        elif action == "resume":
            ctl.resume()
        elif action in ("home", "unlock", "goto", "frame", "air_on", "air_off", "start_job") and ctl.job_active:
            raise RemoteError("c'è un lavoro in corso")
        elif action == "home":
            ctl.home()
        elif action == "unlock":
            ctl.unlock()
        elif action == "goto":
            w.goto_bed(float(x), float(y))
        elif action == "frame":
            w.frame_job("box_laser" if laser else "box")
            if len(self.doc.plates) > 1:
                return {"done": action, "state": (ctl.last_status or {}).get("state"),
                        "plate": self.doc.plate_name(self.doc.current)}
        elif action in ("air_on", "air_off"):
            w.laser.b_air.setChecked(action == "air_on")
        elif action == "start_job":
            # mai partire da soli: la conferma (occhiali, materiale, aria) la dà una persona sullo schermo
            QTimer.singleShot(100, w.start_job)
            return self._where({"status": "conferma richiesta sullo schermo di FreeLaserCut: il lavoro parte solo "
                                          "se l'utente preme Avvia nella finestra di conferma"})
        else:
            raise RemoteError(f"azione sconosciuta: {action}")
        return {"done": action, "state": (ctl.last_status or {}).get("state")}


def _togli_info():
    try:
        info = read_info()
        if info and info.get("pid") == os.getpid():
            os.remove(info_path())
    except OSError:
        pass


def stop(server):
    try:
        server.server.close()
    except (AttributeError, RuntimeError):
        pass
    _togli_info()
