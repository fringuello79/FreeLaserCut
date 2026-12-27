# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Diagnostica: registro della comunicazione con la scheda e rapporto per l'assistenza.

- CommLog tiene in memoria gli ultimi scambi con la scheda (comandi, risposte, cambi di stato, allarmi,
  avanzamento del lavoro) e li salva da solo in diagnostica/ quando qualcosa va storto: allarme, errore,
  lavoro interrotto, connessione persa, oppure un lavoro che sembra fermo (nessun avanzamento per un po'
  con la macchina ferma).
- make_report() crea un unico file .zip da allegare a una segnalazione: versione, sistema, profilo della
  macchina, impostazioni $$ e $I lette, registro errori e registro della comunicazione; dalla 0.17.7 anche la
  descrizione della persona, l'ultimo lavoro (senza il disegno), porte, copie delle impostazioni della scheda,
  azioni recenti, impostazioni della foto selezionata, calibrazione della camera e, solo se scelto, l'immagine
  della finestra. Niente progetti né foto: i percorsi della cartella utente diventano «~».
"""
import json
import os
import platform
import re
import sys
import time
import zipfile
from collections import deque

from PySide6.QtCore import QObject, QTimer

from . import __version__
from .profile import config_dir

MAX_LINES = 600
KEEP_FILES = 10
STALL_SECONDS = 20.0


IGNORED_LOG = "flc_ignorati.log"
_ignored_seen = set()


def ignored(where):
    """Da chiamare dentro un `except Exception:` che lascia proseguire il programma (0.19.2).

    Prima quei punti facevano solo `pass`: se l'errore era un difetto vero (il salvataggio automatico che non
    riesce, lo Stop della guardia fiamme che non parte) non ne restava traccia e il rapporto per l'assistenza non
    lo diceva. Ora resta una riga in flc_ignorati.log, nella cartella dei dati: una sola per punto e per tipo di
    errore a ogni avvio (un errore che si ripete a ogni fotogramma non riempie il disco). Il file entra nel
    rapporto; è separato da flc.log apposta, così «l'ultimo errore del programma» del rapporto resta quello vero.
    Non solleva mai errori e non mostra niente."""
    try:
        et, ev, tb = sys.exc_info()
        if et is None:
            return
        while tb is not None and tb.tb_next is not None:
            tb = tb.tb_next
        spot = f"{os.path.basename(tb.tb_frame.f_code.co_filename)}:{tb.tb_lineno}" if tb is not None else "?"
        key = (where, et.__name__, spot)
        if key in _ignored_seen or len(_ignored_seen) >= 200:
            return
        _ignored_seen.add(key)
        fp = os.path.join(config_dir(), IGNORED_LOG)
        if os.path.exists(fp) and os.path.getsize(fp) > 300_000:  # non cresce all'infinito: riparte da capo
            os.remove(fp)
        with open(fp, "a", encoding="utf-8") as fh:
            fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  FreeLaserCut {__version__}  [{where}]  "
                     f"{et.__name__}: {sanitize(str(ev))[:300]}  ({spot})\n")
    except Exception:  # noqa: BLE001 — il registro degli errori ignorati non deve mai crearne uno
        pass


def diag_dir():
    p = os.path.join(config_dir(), "diagnostica")
    os.makedirs(p, exist_ok=True)
    return p


def _home_variants():
    out = set()
    for h in (os.path.expanduser("~"), os.environ.get("USERPROFILE", ""), os.environ.get("HOME", "")):
        if h and len(h) > 3:
            out.add(h)
            out.add(h.replace("\\", "/"))
            out.add(h.replace("/", "\\"))
    return sorted(out, key=len, reverse=True)


# 0.23.11 (rapporto FDBB): la risposta di $I dei Longer porta in chiaro la rete Wi-Fi di casa, l'indirizzo e il MAC
# della scheda e la password della rete del laser («[MSG:Mode=STA:SSID=…:IP=…:MAC=…]», «…:password=…]»): nel
# rapporto restano solo i nomi dei campi
_NET_FIELDS = re.compile(r"(\b(?:IP|MAC|password)=)[^:\]\s]+", re.IGNORECASE)
# 0.23.15: il nome della rete può avere spazi, certe schede lo scrivono con i due punti («SSID:nome») o in un
# messaggio («Connecting nome»), e un indirizzo MAC ha i due punti dentro. Il nome si toglie fino al prossimo «:» o
# «]» o a fine riga; il MAC intero.
_NET_NOMI = re.compile(r"(\b(?:SSID|SSDI|hostname)\s*[=:]\s*)[^:\]\r\n]+|(\bpassword\s*[=:]\s*)[^\]\r\n]+", re.IGNORECASE)
_NET_MAC = re.compile(r"(\bMAC\s*[=:]\s*)[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5}")
_NET_MSG = re.compile(r"(\[MSG:(?:\s*INFO:)?\s*(?:Connecting(?: to)?|Connected(?: to| with)?|Cannot connect(?: to)?|"
                      r"Disconnected(?: from)?)\s+)(?!STA SSID)[^\]\r\n]+", re.IGNORECASE)
# 0.23.15: alcune schede tengono i dati della rete fra le impostazioni numerate ($50–$59; GrblHAL $70–$79 e
# $300–$399). Nel rapporto il valore di queste impostazioni non entra, in nessuna delle forme in cui compaiono
# («$53=…», «'53': '…'»): resta il numero. Sono gli stessi numeri che laser_request.board_text scarta dalla 0.23.7.
_NET_N = r"(?:5\d|7\d|3\d\d)"
_NET_MASK = "********"  # lo stesso segno di wifi_setup.MASK (0.18.17)
_NET_RIGHE = re.compile(r"(\$" + _NET_N + r"=)[^\r\n]*")
_NET_VOCI = re.compile(r"((['\"])" + _NET_N + r"\2\s*:\s*)(?:(['\"]).*?\3|[^,}\s]+)")


def sanitize(text):
    """Toglie dai testi la cartella dell'utente (che contiene il suo nome): diventa «~». 0.23.11: e i dati della
    rete (nome della rete, indirizzo, MAC, password) che alcune schede scrivono in $I. 0.23.15: e i valori delle
    impostazioni di rete della scheda ($50–$59, $70–$79, $300–$399), scritti come «$53=…» o come «'53': '…'»."""
    if not text:
        return text
    text = _NET_MAC.sub(r"\1***", text)
    text = _NET_NOMI.sub(lambda m: (m.group(1) or m.group(2)) + "***", text)
    text = _NET_FIELDS.sub(r"\1***", text)
    text = _NET_MSG.sub(r"\1***", text)
    text = _NET_RIGHE.sub(r"\1" + _NET_MASK, text)
    text = _NET_VOCI.sub(lambda m: m.group(1) + m.group(2) + _NET_MASK + m.group(2), text)  # stesse virgolette: il JSON resta JSON
    for h in _home_variants():
        text = re.sub(re.escape(h), "~", text, flags=re.IGNORECASE)
    try:
        user = os.environ.get("USERNAME") or os.environ.get("USER") or ""
        if len(user) >= 3:
            text = re.sub(r"([\\/])" + re.escape(user) + r"([\\/])", r"\1~\2", text, flags=re.IGNORECASE)
    except re.error:
        pass
    return text


class CommLog(QObject):
    """Registro circolare della comunicazione con la scheda GRBL."""

    def __init__(self, ctl, parent=None):
        super().__init__(parent)
        self.ctl = ctl
        self.lines = deque(maxlen=MAX_LINES)
        self.saved = []  # file salvati in questa sessione
        self.state = None
        self._last_status = None
        self._progress_t = time.time()
        self._progress_n = -1
        self._stall_noted = False
        self.on_stall = None  # f(messaggio, file): per avvisare l'interfaccia
        self.settings = {}  # ultime $$ lette
        self.info = []  # ultime $I lette
        ctl.settings_ready.connect(lambda d: setattr(self, "settings", dict(d)))
        ctl.info_ready.connect(lambda l: setattr(self, "info", list(l)))
        ctl.line_sent.connect(lambda l: self.add(">", l))
        ctl.line_received.connect(lambda l: self.add("<", l))
        ctl.status_changed.connect(self._status)
        ctl.alarm_raised.connect(lambda c, t: self._anomaly(f"ALLARME {c}: {t}"))
        ctl.error_raised.connect(lambda c, t, l: self._error(c, t, l))
        ctl.connection_changed.connect(self._connection)
        note = getattr(ctl, "note", None)
        if note is not None:
            note.connect(self._note)  # 0.21.2: fatti scritti da altre parti (calibrazioni, riavvii della scheda)
        ctl.job_progress.connect(self._progress)
        ctl.job_finished.connect(self._finished)
        self._timer = QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self._watch)
        self._timer.start()

    # ---------------------------------------------------------------- registrazione
    def add(self, kind, text):
        self.lines.append((time.time(), kind, str(text)))

    def _status(self, st):
        self._last_status = st
        state = st.get("state", "")
        if state != self.state:
            self.state = state
            pos = st.get("MPos") or st.get("WPos") or []
            extra = (" MPos " + ",".join(f"{v:.2f}" for v in pos[:2])) if pos else ""
            self.add("=", f"stato {state}{extra} F{st.get('feed', 0):.0f} S{st.get('power', 0):.0f}")

    def _note(self, text):
        self.add("#", text)

    def _error(self, code, text, line):
        self.add("!", f"error:{code} {text}" + (f"  [{line}]" if line else ""))
        self.save("errore")

    def _connection(self, ok, msg):
        self.add("#", ("connessa: " if ok else "disconnessa: ") + (msg or ""))
        if not ok and msg and msg.startswith(("Connessione persa", "Errore")):
            self.save("connessione")

    def _progress(self, done, total):
        self._progress_t = time.time()
        self._stall_noted = False
        if done <= 3 or done == total or done - self._progress_n >= 200:
            self._progress_n = done
            self.add("~", f"lavoro {done}/{total}")

    def _finished(self, ok, msg):
        self.add("#", f"fine lavoro ({'ok' if ok else 'interrotto'}): {msg}")
        if not ok:
            self.save("lavoro-interrotto")

    def _anomaly(self, text):
        self.add("!", text)
        self.save("allarme")

    def _watch(self):
        """Un lavoro attivo che non avanza da un po' con la macchina ferma: lo annoto e salvo il registro."""
        ctl = self.ctl
        if not getattr(ctl, "job_active", False):
            self._progress_t = time.time()
            return
        idle = (self.state or "") in ("Idle", "Alarm", "Hold", "Door", "")
        if not self._stall_noted and idle and time.time() - self._progress_t > STALL_SECONDS:
            self._stall_noted = True
            msg = (f"il lavoro non avanza da {STALL_SECONDS:.0f} s (stato {self.state or '?'}, "
                   f"righe confermate {getattr(ctl, '_job_done', '?')}/{getattr(ctl, '_job_total', '?')}, "
                   f"in attesa {len(getattr(ctl, '_inflight', []))})")
            self.add("!", msg)
            path = self.save("lavoro-fermo")
            if self.on_stall is not None:
                self.on_stall(msg, path)

    # ---------------------------------------------------------------- salvataggio
    def text(self):
        out = [f"FreeLaserCut {__version__} — registro della comunicazione con la scheda",
               f"porta: {getattr(self.ctl, 'port', None) or '-'}  ·  creato {time.strftime('%Y-%m-%d %H:%M:%S')}",
               "legenda: > inviato  < ricevuto  = cambio di stato  ~ avanzamento  # evento  ! problema", ""]
        for t, kind, line in self.lines:
            ms = int((t % 1) * 1000)
            out.append(f"{time.strftime('%H:%M:%S', time.localtime(t))}.{ms:03d} {kind} {line}")
        return sanitize("\n".join(out) + "\n")

    def save(self, reason):
        try:
            d = diag_dir()
            path = os.path.join(d, f"comunicazione-{time.strftime('%Y%m%d-%H%M%S')}-{reason}.log")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(self.text())
                box = getattr(self.ctl, "box", None)  # 0.23.6: i numeri veri dell'invio di quel lavoro
                if box is not None and box.has_data():
                    fh.write("\n" + box.text())
            self.saved.append(path)
            files = sorted(f for f in os.listdir(d) if f.startswith("comunicazione-"))
            for old in files[:-KEEP_FILES]:
                try:
                    os.remove(os.path.join(d, old))
                except OSError:
                    pass
            return path
        except OSError:
            return None


def launch_kind(executable=None):
    """Da dove gira questa copia: Microsoft Store, installatore per Windows, AppImage per Linux o codice sorgente."""
    exe = executable or sys.executable
    if "WindowsApps" in exe:
        return "installato · Microsoft Store"
    if "Programs" in exe and sys.platform == "win32":
        return "installato"
    from . import linux

    if linux.appimage_path(executable=exe):
        return "AppImage (Linux)"
    return "sorgente"


def system_info(win=None):
    """Testo con versione, sistema, schermo, interfaccia e macchina (niente dati personali)."""
    from PySide6 import __version__ as pyside_ver
    from PySide6.QtCore import qVersion
    from PySide6.QtGui import QGuiApplication

    lines = [f"FreeLaserCut {__version__}",
             f"Sistema: {platform.platform()} ({platform.machine()})",
             f"Python {sys.version.split()[0]} · PySide6 {pyside_ver} · Qt {qVersion()}",
             f"Avvio: {launch_kind()}"]
    if sys.platform.startswith("linux"):  # 0.18.0: la versione per Linux la collauda chi la usa, con questi dati
        try:
            from . import linux

            lines += linux.system_lines()
        except Exception as ex:  # noqa: BLE001
            lines.append(f"Linux: informazioni non lette ({type(ex).__name__}: {ex})")
    try:
        for i, s in enumerate(QGuiApplication.screens()):
            g = s.geometry()
            lines.append(f"Schermo {i + 1}: {g.width()}×{g.height()} · scala {s.devicePixelRatio():g} · {s.logicalDotsPerInch():.0f} dpi")
    except Exception:  # noqa: BLE001
        pass
    for mod in ("numpy", "cv2", "numba", "PIL", "serial"):
        try:
            m = __import__(mod)
            lines.append(f"{mod} {getattr(m, '__version__', '?')}")
        except Exception as ex:  # noqa: BLE001
            lines.append(f"{mod}: NON caricato ({type(ex).__name__}: {ex})")
    if win is not None:
        try:
            from .i18n import language

            lines.append(f"Lingua: {language()}")
        except Exception:  # noqa: BLE001
            pass
        try:
            from .ui.banco import ui_mode

            lines.append(f"Interfaccia: {ui_mode()}")
        except Exception:  # noqa: BLE001
            pass
        p = getattr(win, "profile", None)
        if p is not None:
            lines.append("")
            lines.append("Profilo della macchina:")
            try:
                from dataclasses import asdict

                for k, v in asdict(p).items():
                    lines.append(f"  {k} = {v}")
            except Exception:  # noqa: BLE001
                lines.append(f"  {getattr(p, 'name', '?')}")
        ctl = getattr(win, "ctl", None)
        if ctl is not None:
            lines.append(f"Connessa: {getattr(ctl, 'connected', False)} · porta {getattr(ctl, 'port', None) or '-'}"
                         f" · homing fatto: {getattr(ctl, 'homed', False)}")
    return sanitize("\n".join(lines) + "\n")


# ====================================================================== 0.17.7: rapporto più completo
def new_code():
    """Codice del rapporto, per collegare email, discussione e correzione: FLC-AAAAMMGG-HHMM-xxxx."""
    import secrets

    return time.strftime("FLC-%Y%m%d-%H%M-") + secrets.token_hex(2).upper()


def env_text(win=None, code=""):
    """Lingua e separatori di Windows (la virgola al posto del punto è una causa classica di valori letti male),
    processori, simulatore, codice del rapporto."""
    lines = []
    if code:
        lines.append(f"Codice del rapporto: {code}")
    try:
        from PySide6.QtCore import QLocale

        loc = QLocale.system()
        lines.append(f"Impostazioni internazionali: {loc.name()} · separatore decimale «{loc.decimalPoint()}» · "
                     f"migliaia «{loc.groupSeparator()}»")
    except Exception:  # noqa: BLE001
        pass
    lines.append(f"Fuso orario: {time.strftime('%z')} · processori: {os.cpu_count()}")
    try:  # 0.23.13: come si aggiorna questa copia e com'è andato l'ultimo controllo
        from . import updater

        lines.append(sanitize(updater.status_text(getattr(win, "qs", None))))
    except Exception:  # noqa: BLE001
        ignored("rapporto: stato degli aggiornamenti")
    from . import moduli

    if moduli.summary():  # 0.21.2
        lines.append(moduli.summary())
    ctl = getattr(win, "ctl", None)
    if ctl is not None:
        from .grbl import SIM_PORT

        lines.append(f"Simulatore in uso: {'sì' if getattr(ctl, 'port', None) == SIM_PORT else 'no'}")
        lines.append(f"Velocità della porta: {getattr(ctl, 'baud', '?')} · buffer {getattr(ctl, 'rx_buffer', '?')}"
                     f" · buffer grande provato: {getattr(ctl, 'trusted_buffer', False)}"
                     f" · dichiarato {getattr(ctl, 'buffer_declared', 0)}"
                     f" · prova del buffer: "
                     + ("superata" if getattr(ctl, "buffer_probed_ok", False) else
                        {"ok": "superata", "no": "non superata"}.get(
                            getattr(ctl, "buffer_memory", {}).get(getattr(ctl, "board_signature", lambda: "")()),
                            "non fatta")))
        win_fn = getattr(ctl, "window", None)
        if callable(win_fn):  # 0.20.6: invio a pacchi piccoli in rete e righe arrivate rovinate
            try:
                wb, wl = win_fn()
                lines.append(f"Invio: {wb} byte · {'righe senza limite' if wl is None else f'{wl} righe'} in viaggio"
                             f" · righe arrivate rovinate: {getattr(ctl, 'garbled_lines', 0)}")
            except (TypeError, ValueError):
                pass
        try:  # 0.23.15: le ore del laser di questa macchina (solo i totali: servono a capire l'età di un modulo)
            ore = getattr(win, "ore", None)
            riga = ore.store.riassunto(ore.chiave()) if ore is not None else ""
            if riga:
                lines.append("Ore del laser: " + riga)
        except Exception:  # noqa: BLE001
            ignored("rapporto: ore del laser")
        src = getattr(getattr(win, "camera", None), "src", None)
        if src is not None:
            fps = getattr(src, "fps", None)
            extra = f" · {fps():.0f} fotogrammi/s{' · a riposo' if getattr(src, 'idle', False) else ''}" \
                if callable(fps) else ""  # 0.20.1
            lines.append(f"Telecamera: {getattr(src, 'index', '?')} · modo {getattr(src, 'mode', getattr(src, 'method', '-'))}"
                         f" · {getattr(src, 'size', '?')} · nera: {getattr(src, 'black', '?')}{extra}")
        hsrc = getattr(getattr(getattr(win, "camera", None), "head", None), "src", None)
        if hsrc is not None and callable(getattr(hsrc, "fps", None)):  # 0.20.1
            lines.append(f"Camera della testa: {getattr(hsrc, 'index', '?')} · {getattr(hsrc, 'size', '?')}"
                         f" · {hsrc.fps():.0f} fotogrammi/s{' · a riposo' if getattr(hsrc, 'idle', False) else ''}")
            if callable(getattr(hsrc, "health", None)):  # 0.25.1 (B02E): la media dall'apertura non basta
                lines.append(f"Camera della testa, lettura: {hsrc.health()} · riaperture {getattr(hsrc, 'n_reopen', 0)}")
        la = getattr(ctl, "_last_alarm", (0, 0.0))
        if la and la[0]:
            lines.append(f"Ultimo allarme: {la[0]} ({time.strftime('%H:%M:%S', time.localtime(la[1]))})")
    try:  # 0.20.1: rallentamenti della finestra e processore usato (rapporto del 15/11: «va tutto a rilento»)
        from .app import perf_text

        pt = perf_text()
        if pt:
            lines.append(pt)
        from . import perfstats  # 0.20.5: gli scatti brevi mentre si trascina (sotto gli 0,7 s non si contano sopra)

        dt = perfstats.text()
        if dt:
            lines.append(dt)
        doc = getattr(getattr(win, "editor", None), "doc", None)
        if doc is not None and hasattr(doc, "shapes"):
            lines.append(f"Forme nel progetto: {len(doc.shapes)}")
        mem = getattr(win, "_riuso", None)  # 0.23.18: riuso del lavoro già preparato (core/riuso.py)
        if mem is not None:
            a = getattr(win, "acts", {}).get("job_reuse")
            lines.append(f"Lavoro preparato: {mem.preparati} volte · riusato {mem.riusi} · senza impronta {mem.rinunce}"
                         f" · ultima impronta {mem.ms_impronta:.0f} ms"
                         + ("" if a is None or a.isChecked() else " · riuso spento dalle Preferenze")
                         + (" · sospeso per questo disegno" if mem.sospeso else "")
                         + (f" · motivo: {mem.ultimo_motivo}" if mem.ultimo_motivo else ""))
    except Exception:  # noqa: BLE001
        pass
    return "\n".join(lines) + "\n"


def job_text(win):
    """L'ultimo lavoro preparato o inciso: livelli, partenza, ingombro, righe e dove si è fermato. Niente disegno."""
    job = getattr(win, "job", None)
    ctl = getattr(win, "ctl", None)
    out = []
    if job is not None:
        b = getattr(job, "bounds", None)
        out.append(f"Righe di G-code: {len(job.lines)} · tempo stimato {int(job.seconds)} s")
        if b is not None:
            out.append(f"Ingombro: {b.width():.1f} × {b.height():.1f} mm da X{b.left():.1f} Y{b.top():.1f}")
        for st in getattr(job, "layers", []) or []:
            out.append(f"Livello {st.name}: {st.mode} · {getattr(st, 'speed', 0):g} mm/min · {getattr(st, 'power', 0):g}%"
                       f" · {st.items} oggetti · {st.cut_mm:.0f} mm · {st.lines} righe")
        for w in getattr(job, "warnings", []) or []:
            out.append(f"Avviso: {w}")
        for c in getattr(job, "stream", []) or []:
            out.append(f"Foto: {c}")
        lp = getattr(win, "laser", None)
        try:
            out.append(f"Partenza: {lp.start_from.currentData()} · punto {lp.anchor.value}")
        except Exception:  # noqa: BLE001
            pass
        try:  # 0.23.3: impostazioni del rotativo, compresa «Inverti il senso di rotazione»
            r = win.rotary_settings()
            out.append("Rotativo: spento" if not r else
                       f"Rotativo: asse {r.get('axis')} · {r.get('kind')} · {r.get('mm_per_rev'):g} mm per giro · rullo "
                       f"{r.get('roller_d'):g} · oggetto {r.get('object_d'):g} · senso invertito "
                       f"{'sì' if r.get('invert') else 'no'}")
        except Exception:  # noqa: BLE001
            pass
        out.append("")
        out.append("Prime righe del G-code:")
        out += job.lines[:40]
        out.append("…")
        out += job.lines[-15:]
    if ctl is not None and getattr(ctl, "job_lines", None):
        n, a = len(ctl.job_lines), getattr(ctl, "job_acked", 0)
        out.append("")
        out.append(f"Ultimo lavoro mandato alla scheda: {a} righe confermate su {n}")
        if 0 < a < n:
            out.append("Righe intorno a dove si è fermato:")
            out += [f"{i + 1}: {ctl.job_lines[i]}" for i in range(max(0, a - 5), min(n, a + 5))]
    return "\n".join(out) + "\n" if out else ""


def ports_text():
    try:
        from . import machines

        rows = machines.describe_ports()
    except Exception as ex:  # noqa: BLE001
        return f"Porte: non lette ({ex})\n"
    out = ["Porte seriali viste:"]
    for p in rows:
        vid = f"{p.vid:04X}:{p.pid:04X}" if p.vid is not None and p.pid is not None else "-"
        out.append(f"{p.device} · {p.chip or '-'} · {vid} · {p.description} · driver {p.driver or '-'}")
    if len(out) == 1:
        out.append("(nessuna)")
    return "\n".join(out) + "\n"


def backups_text(n=6):
    """Le ultime copie delle impostazioni della scheda: dicono se un valore (per esempio $131) è cambiato."""
    try:
        from . import board_backup

        items = board_backup.list_backups()[:n]
    except Exception:  # noqa: BLE001
        return ""
    out = []
    for path, _meta in items:
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                from .wifi_setup import mask_line  # 0.18.17: le copie fatte prima avevano la password del Wi-Fi

                out.append(f"===== {os.path.basename(path)}\n" + "\n".join(mask_line(l) for l in fh.read().splitlines()))
        except OSError:
            continue
    return "\n".join(out)


def photo_text(win):
    """Impostazioni di Prepara foto delle foto selezionate (aiuti del soggetto compresi): niente immagine."""
    try:
        from .core.document import ImageShape

        sel = [s for s in win.editor.selection if isinstance(s, ImageShape)]
    except Exception:  # noqa: BLE001
        return ""
    out = []
    for im in sel[:3]:
        out.append(json.dumps({"larghezza_mm": round(im.w, 2), "altezza_mm": round(im.h, 2), "livello": im.layer,
                               "prepara_foto": getattr(im, "photo", None)}, indent=1, ensure_ascii=False))
    return "\n".join(out) + ("\n" if out else "")


def cameras_log_text(win=None):
    """0.18.1: cosa è successo con le telecamere (modi di lettura provati, luminosità, rete), senza immagini."""
    try:
        from . import camera

        lines = []
        src = getattr(getattr(win, "camera", None), "src", None)
        if src is not None:
            lines.append(f"Telecamera aperta: {getattr(src, 'index', '?')} · modo {getattr(src, 'mode', getattr(src, 'method', '-'))}"
                         f" · {getattr(src, 'size', '?')} · nera: {getattr(src, 'black', '?')}"
                         + (f" · errore: {src.error}" if getattr(src, "error", "") else ""))
        names, probes = dict(camera.NAMES), dict(camera.LAST_PROBE)  # copie: la ricerca può cambiarli intanto
        if names:
            lines.append("Nomi: " + "; ".join(f"{i}={n}" for i, n in names.items()))
        for i, d in sorted(probes.items(), key=lambda kv: str(kv[0])):
            lines.append(f"Ricerca camera {i}: {d}")
        return camera.safe_url("\n".join(lines + [""] + list(camera.CAMERA_LOG)) + "\n")
    except Exception:  # noqa: BLE001
        return ""


def camera_text():
    try:
        from .camera import camera_file

        if os.path.exists(camera_file()):
            with open(camera_file(), encoding="utf-8") as fh:
                return fh.read()
    except Exception:  # noqa: BLE001
        pass
    return ""


def head_measures_text():
    """0.20.6: le misure dell'ultima calibrazione completa della camera della testa (head_grid.save_measures)."""
    try:
        from .head_grid import measures_file

        if os.path.exists(measures_file()):
            with open(measures_file(), encoding="utf-8") as fh:
                return fh.read()
    except Exception:  # noqa: BLE001
        pass
    return ""


def head_work_text():
    """0.25.1: i numeri dell'ultima misura della camera della testa su un lavoro (head_autocal). Niente foto."""
    try:
        from .head_autocal import testo_misura

        return testo_misura()
    except Exception:  # noqa: BLE001
        return ""


_ERR_WORDS = ("Error", "Exception", "ERRORE", "Errore", "Traceback")


def last_error_text(cfg=None):
    """0.17.8: l'ultima riga d'errore dei registri del programma, in una riga. Serve al ricevitore per
    riconoscere i rapporti con lo stesso problema (nessun dato personale: passa da sanitize)."""
    cfg = cfg or config_dir()
    for fn in ("flc_crash.log", "flc.log"):
        fp = os.path.join(cfg, fn)
        if not os.path.exists(fp):
            continue
        try:
            with open(fp, encoding="utf-8", errors="replace") as fh:
                tail = fh.read()[-60_000:].splitlines()
        except OSError:
            continue
        for line in reversed(tail):
            t = line.strip()
            if t and any(w in t for w in _ERR_WORDS) and not t.startswith("Traceback"):
                return sanitize(t)[:300]
    return ""


def last_error_when(cfg=None):
    """0.23.14: quando è stato scritto l'errore di last_error_text e con quale versione: «2026-11-21 13:49:32 ·
    versione 0.21.1», oppure "" se non si sa. I registri si allungano per mesi: senza la data un errore vecchio, di una
    versione di settimane prima, sembrava un difetto della versione appena uscita (rapporto EAB4 del 7/12/2026)."""
    import re

    cfg = cfg or config_dir()
    for fn in ("flc_crash.log", "flc.log"):
        fp = os.path.join(cfg, fn)
        if not os.path.exists(fp):
            continue
        try:
            with open(fp, encoding="utf-8", errors="replace") as fh:
                tail = fh.read()[-60_000:].splitlines()
        except OSError:
            continue
        for i in range(len(tail) - 1, -1, -1):
            t = tail[i].strip()
            if t and any(w in t for w in _ERR_WORDS) and not t.startswith("Traceback"):
                for j in range(i, -1, -1):  # l'intestazione dell'avvio o della scrittura che lo precede
                    m = re.match(r"=== (?:avvio )?(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s+FreeLaserCut (\S+)", tail[j])
                    if m:
                        return f"{m.group(1)} · versione {m.group(2)}"
                return ""
    return ""


def summary_text(user=None, code="", win=None):
    """Riassunto in chiaro che va nel corpo dell'email (il rapporto completo è nello .zip)."""
    parts = []
    if user:
        parts.append(user_text(user))
    parts.append(system_info(win))
    parts.append(env_text(win, code))
    err = last_error_text()
    if err:
        quando = last_error_when()
        # la data va su una riga a parte: chi riceve riconosce i rapporti uguali dalla riga dell'errore, che resta com'era
        parts.append(f"Ultimo errore del programma: {err}\n" + (f"   (scritto il {quando})\n" if quando else ""))
    return sanitize("\n".join(parts))


THANKS_LINE = "Nome per i ringraziamenti (la persona vuole comparire nell'elenco): {0}\n"


def user_text(user):
    """La descrizione scritta dalla persona."""
    u = user or {}
    text = ("Oggetto: {0}\nCosa stavi facendo:\n{1}\n\nCosa ti aspettavi:\n{2}\n\nCosa è successo:\n{3}\n\n"
            "Succede: {4}\n").format(u.get("oggetto", ""), u.get("facevi", ""), u.get("aspettavi", ""),
                                     u.get("successo", ""), u.get("frequenza", ""))
    if u.get("grazie"):  # 0.20.5: facoltativo, solo se la persona vuole comparire fra i ringraziamenti
        text += THANKS_LINE.format(u["grazie"])
    return text



# ---------------------------------------------------------------- 0.23.13: immagini nel rapporto
TEXT_EXT = (".log", ".txt", ".csv", ".json")
IMAGE_EXT = (".jpg", ".jpeg", ".png")
IMAGES_MAX_BYTES = 3 * 1024 * 1024  # tutte le foto della diagnostica insieme
IMAGES_MAX = 12
PHOTOS_MAX = 3  # foto scelte dalla persona
PHOTO_SIDE = 1600


def _kind(name):
    n = str(name).lower()
    return "text" if n.endswith(TEXT_EXT) else "image" if n.endswith(IMAGE_EXT) else None


def diag_image_names(folder=None):
    """Le foto della camera salvate nella diagnostica (guardia fiamme, calibrazioni)."""
    d = folder or os.path.join(config_dir(), "diagnostica")
    try:
        return sorted(f for f in os.listdir(d) if _kind(f) == "image")
    except OSError:
        return []


def diag_images(folder, names, budget=IMAGES_MAX_BYTES, limit=IMAGES_MAX):
    """Le foto più nuove, byte per byte come sono sul disco, finché stanno nel limite.
    -> ([(nome, byte)], {nome: perché non è entrata})."""
    def age(fn):
        try:
            return os.path.getmtime(os.path.join(folder, fn))
        except OSError:
            return 0.0

    got, why, used = [], {}, 0
    for fn in sorted(names, key=lambda f: (-age(f), f)):
        fp = os.path.join(folder, fn)
        try:
            size = os.path.getsize(fp)
            if len(got) >= limit or used + size > budget:
                why[fn] = f"non allegata: oltre il limite ({size} byte)"
                continue
            with open(fp, "rb") as fh:
                data = fh.read()
        except OSError:
            why[fn] = "non si legge"
            continue
        used += len(data)
        got.append((fn, data))
    return sorted(got), why


def user_photos(paths, side=PHOTO_SIDE, limit=PHOTOS_MAX):
    """Le foto scelte dalla persona, rimpicciolite a `side` pixel di lato e salvate in JPEG (senza i dati della
    fotocamera: posizione, modello). Un file che non è un'immagine si salta."""
    out = []
    for p in list(paths or ())[:limit]:
        try:
            import cv2
            import numpy as np

            with open(p, "rb") as fh:
                img = cv2.imdecode(np.frombuffer(fh.read(), np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                continue
            h, w = img.shape[:2]
            k = side / float(max(h, w))
            if k < 1.0:
                img = cv2.resize(img, (max(1, int(round(w * k))), max(1, int(round(h * k)))), interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
            if ok:
                out.append(buf.tobytes())
        except Exception:  # noqa: BLE001 — una foto che non si apre non ferma il rapporto
            ignored("rapporto: foto scelta dalla persona")
    return out


def contents_text(z, skipped=()):
    """Elenco dei file del rapporto con misura e impronta SHA-256: da lontano si vede se un file è arrivato intero."""
    import hashlib

    lines = ["File del rapporto: nome · byte · SHA-256"]
    for info in z.infolist():
        lines.append(f"{info.filename} · {info.file_size} · {hashlib.sha256(z.read(info.filename)).hexdigest()}")
    if skipped:
        lines.append("")
        lines.append("Non allegati:")
        lines += [f"{sanitize(str(n))} · {r}" for n, r in skipped]
    return "\n".join(lines) + "\n"


def make_report(path, win=None, comm=None, extra=None, user=None, screenshot=None, code="", photo=True, images=False,
                attach=()):
    """Crea il rapporto .zip in `path`. Ritorna l'elenco dei file messi dentro.
    user: descrizione scritta dalla persona (dict); screenshot: PNG della finestra (bytes), solo se l'ha scelto;
    photo: impostazioni di Prepara foto delle foto selezionate. images: anche le foto della camera salvate nella
    diagnostica (solo se la persona lo ha scelto: mostrano il suo piano di lavoro); attach: foto scelte da lei."""
    cfg = config_dir()
    names = []
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        if user:
            z.writestr("descrizione.txt", sanitize(user_text(user)))
            names.append("descrizione.txt")
        z.writestr("sistema.txt", system_info(win) + "\n" + sanitize(env_text(win, code)))
        names.append("sistema.txt")
        if win is not None:
            for name, txt in (("ultimo-lavoro.txt", job_text(win)), ("porte.txt", ports_text()),
                              ("copie-impostazioni-scheda.txt", backups_text()),
                              ("azioni-recenti.txt", "\n".join(getattr(win, "crumbs", []) or [])),
                              ("foto-selezionata.txt", photo_text(win) if photo else ""),
                              ("calibrazione-camera.json", camera_text()),
                              ("camera-testa-misure.json", head_measures_text()),
                              ("camera-testa-lavoro.json", head_work_text()),
                              ("telecamere.txt", cameras_log_text(win))):
                if txt and txt.strip():
                    z.writestr(name, sanitize(txt))
                    names.append(name)
        if screenshot:
            z.writestr("finestra.png", screenshot)
            names.append("finestra.png")
        if comm is not None:
            z.writestr("comunicazione-ora.log", sanitize(comm.text()))  # 0.23.11: anche qui i dati della rete
            names.append("comunicazione-ora.log")
            if comm.settings or comm.info:
                from .wifi_setup import mask_settings  # 0.18.17: la password del Wi-Fi non entra nel rapporto

                txt = "\n".join(comm.info) + "\n\n" + "\n".join(f"${k}={v}" for k, v in sorted(
                    mask_settings(comm.settings).items(), key=lambda kv: (len(str(kv[0])), str(kv[0]))))
                z.writestr("impostazioni-grbl.txt", sanitize(txt + "\n"))
                names.append("impostazioni-grbl.txt")
        box = getattr(getattr(win, "ctl", None), "box", None)  # 0.23.6: scatola nera dell'ultimo lavoro
        try:
            if box is not None and box.has_data():
                z.writestr("scatola-nera.txt", box.text())
                z.writestr("scatola-nera-eventi.csv", box.csv())
                names += ["scatola-nera.txt", "scatola-nera-eventi.csv"]
        except Exception:  # noqa: BLE001
            ignored("rapporto: scatola nera dell'invio")
        for fn in ("flc.log", "flc_crash.log", IGNORED_LOG):
            fp = os.path.join(cfg, fn)
            if os.path.exists(fp):
                with open(fp, encoding="utf-8", errors="replace") as fh:
                    txt = fh.read()[-400_000:]  # le ultime ~400 KB bastano
                z.writestr(fn, sanitize(txt))
                names.append(fn)
        d = os.path.join(cfg, "diagnostica")
        skipped = []
        if os.path.isdir(d):
            # 0.23.13: i testi e le immagini si contano a parte (le foto toglievano il posto ai registri) e le
            # immagini entrano come byte: lette come testo arrivavano rovinate (rapporto 4B3A, guardia fiamme)
            every = sorted(os.listdir(d))
            for fn in [f for f in every if _kind(f) == "text"][-KEEP_FILES:]:
                try:
                    with open(os.path.join(d, fn), encoding="utf-8", errors="replace") as fh:
                        z.writestr("diagnostica/" + fn, sanitize(fh.read()))
                    names.append("diagnostica/" + fn)
                except OSError:
                    skipped.append((fn, "non si legge"))
            pics = [f for f in every if _kind(f) == "image"]
            got, why = diag_images(d, pics) if images else ([], {f: "foto non allegate (non richieste)" for f in pics})
            for fn, data in got:
                z.writestr("diagnostica/" + fn, data)
                names.append("diagnostica/" + fn)
            skipped += sorted(why.items())
            skipped += [(f, "tipo di file non previsto") for f in every if _kind(f) is None]
        for i, data in enumerate(user_photos(attach)):  # 0.23.13: foto scelte dalla persona (al più 3, rimpicciolite)
            z.writestr(f"foto-{i + 1}.jpg", data)
            names.append(f"foto-{i + 1}.jpg")
        try:  # 0.22.3: i diari di «Studia la macchina» (solo dati della macchina, scritti man mano)
            from .studio import file_per_rapporto

            for name, txt in file_per_rapporto():
                z.writestr(name, sanitize(txt))
                names.append(name)
        except Exception:  # noqa: BLE001
            ignored("rapporto: diari dello studio della macchina")
        for name, data in (extra or {}).items():
            z.writestr(name, sanitize(data if isinstance(data, str) else json.dumps(data, indent=1, ensure_ascii=False)))
            names.append(name)
        z.writestr("contenuto.txt", contents_text(z, skipped))
        names.append("contenuto.txt")
    return names
