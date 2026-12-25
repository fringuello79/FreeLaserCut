# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.6, funzione in prova (solo con le funzioni in prova sbloccate): registratore del traffico USB dell'incisore.

A che cosa serve: capire che cosa passa davvero sul cavo fra il PC e l'incisore, con i tempi al millesimo, con
qualsiasi programma (FreeLaserCut, o un altro mentre FreeLaserCut non è collegato) e qualsiasi macchina. Si registra
lo stesso lavoro con due programmi e si confrontano le due registrazioni.

Come: su Windows la registrazione la fa USBPcap (programma libero, va installato a parte: questo modulo non lo
contiene e non lo scarica). Qui c'è solo: avviare e fermare USBPcapCMD, leggere il file .pcap, **tenere solo i
pacchetti dell'incisore** (quelli di tastiera, mouse, telecamere e di ogni altro apparecchio si buttano prima di
salvare o mandare qualsiasi cosa), ricostruire le righe mandate e le risposte, e fare gli stessi conti della scatola
nera dell'invio, così le due letture si confrontano.

Limiti dichiarati: provato solo su registrazioni finte costruite secondo il formato pubblico di USBPcap; l'avvio di
USBPcapCMD su un PC vero è da collaudare. Linux e macOS: non ancora.
"""
import os
import struct
import subprocess
import sys

LINKTYPE_USBPCAP = 249
# VID:PID degli adattatori che gli incisori usano di solito (elenco aperto: serve solo a proporre quello giusto)
KNOWN = {
    (0x1A86, 0x7523): "CH340 (seriale USB)", (0x1A86, 0x7522): "CH340K (seriale USB)",
    (0x1A86, 0x55D4): "CH9102 (seriale USB)", (0x1A86, 0x5512): "CH341 (K40, scheda M2 Nano)",
    (0x10C4, 0xEA60): "CP210x (seriale USB)", (0x0403, 0x6001): "FTDI FT232 (seriale USB)",
    (0x0403, 0x6015): "FTDI FT231X (seriale USB)", (0x0483, 0x5740): "STM32 (seriale USB)",
    (0x303A, 0x1001): "ESP32 (USB della scheda)", (0x303A, 0x4001): "ESP32 (USB della scheda)",
    (0x2341, 0x0043): "Arduino Uno", (0x2341, 0x0010): "Arduino Mega", (0x1D50, 0x6015): "Smoothieboard",
}
FTDI_VID = 0x0403
BULK, CONTROL = 3, 2


# ============================================================================ lettura del .pcap
def read_pcap(path):
    """-> (intestazione grezza di 24 byte, lista di pacchetti). Ogni pacchetto: dict con t (secondi), raw (il record
    intero, per riscriverlo uguale), bus, device, endpoint, transfer, completion (True = risposta dell'apparecchio),
    data (bytes dopo l'intestazione di USBPcap)."""
    with open(path, "rb") as fh:
        blob = fh.read()
    if len(blob) < 24:
        raise ValueError("file troppo corto: non è una registrazione")
    magic = blob[:4]
    if magic == b"\xd4\xc3\xb2\xa1":
        e, frac = "<", 1e-6
    elif magic == b"\x4d\x3c\xb2\xa1":
        e, frac = "<", 1e-9
    else:
        raise ValueError("non è un file .pcap di USBPcap (pcapng o altro formato non è previsto)")
    link = struct.unpack(e + "I", blob[20:24])[0]
    if link != LINKTYPE_USBPCAP:
        raise ValueError(f"non è una registrazione USB di USBPcap (tipo {link})")
    out, i, n = [], 24, len(blob)
    while i + 16 <= n:
        sec, sub, incl, _orig = struct.unpack(e + "IIII", blob[i:i + 16])
        rec = blob[i:i + 16 + incl]
        body = rec[16:]
        i += 16 + incl
        if len(body) < 27 or len(body) != incl:
            continue  # record troncato: si salta
        hlen, _irp, _status, _func, info, bus, dev, ep, tr, dlen = struct.unpack("<HQIHBHHBBI", body[:27])
        if hlen < 27 or hlen > len(body):
            continue
        out.append({"t": sec + sub * frac, "raw": rec, "bus": bus, "device": dev, "endpoint": ep, "transfer": tr,
                    "completion": bool(info & 1), "data": body[hlen:hlen + dlen] if dlen else b""})
    return blob[:24], out


def devices(packets):
    """Apparecchi visti nella registrazione -> {(bus, device): {"vid", "pid", "name", "packets", "bulk_bytes"}}.
    VID e PID vengono dal descrittore dell'apparecchio (18 byte che cominciano con 12 01), che USBPcap mette
    all'inizio della registrazione con l'opzione --inject-descriptors."""
    out = {}
    for p in packets:
        d = out.setdefault((p["bus"], p["device"]), {"vid": None, "pid": None, "name": "", "packets": 0,
                                                     "bulk_bytes": 0})
        d["packets"] += 1
        if p["transfer"] == BULK:
            d["bulk_bytes"] += len(p["data"])
        elif p["transfer"] == CONTROL and d["vid"] is None:
            b = p["data"]
            k = b.find(b"\x12\x01")
            if 0 <= k <= 8 and len(b) >= k + 18 and b[k + 17] >= 1 and b[k + 7] in (8, 16, 32, 64):
                d["vid"], d["pid"] = struct.unpack("<HH", b[k + 8:k + 12])
                d["name"] = KNOWN.get((d["vid"], d["pid"]), "")
    return out


def looks_like_laser(packets, key):
    """Senza descrittore: l'apparecchio parla come un incisore? (risposte «ok», stati «<Idle|…», saluto di GRBL)"""
    seen = b""
    for p in packets:
        if (p["bus"], p["device"]) == key and p["transfer"] == BULK and p["data"]:
            seen += p["data"][:64]
            if len(seen) > 20000:
                break
    return any(m in seen for m in (b"ok\r\n", b"<Idle|", b"<Run|", b"Grbl ", b"for help]", b"MPos:"))


def pick_laser(packets, devs=None):
    """-> lista delle chiavi (bus, device) da tenere: adattatori conosciuti, o quelli che parlano come un incisore.
    Lista vuota = non riconosciuto (allora non si salva e non si manda niente: lo sceglie la persona)."""
    devs = devices(packets) if devs is None else devs
    known = [k for k, d in devs.items() if (d["vid"], d["pid"]) in KNOWN]
    if known:
        return sorted(known)
    return sorted(k for k in devs if looks_like_laser(packets, k))


def filter_pcap(src, dst, keep):
    """Riscrive la registrazione tenendo SOLO i pacchetti degli apparecchi in keep. -> (tenuti, buttati)."""
    head, packets = read_pcap(src)
    keep = set(keep)
    if not keep:
        raise ValueError("nessun apparecchio da tenere: non scrivo niente")
    kept = 0
    with open(dst, "wb") as fh:
        fh.write(head)
        for p in packets:
            if (p["bus"], p["device"]) in keep:
                fh.write(p["raw"])
                kept += 1
    return kept, len(packets) - kept


# ============================================================================ che cosa è passato sul cavo
def serial_events(packets, key, vid=None):
    """Il traffico di un adattatore seriale -> eventi in ordine di tempo: ("tx", t, bytes) dal PC, ("rx", t, bytes)
    dalla scheda. I dati mandati stanno nel pacchetto di andata, quelli ricevuti nella risposta. Gli adattatori FTDI
    mettono due byte di stato davanti a ogni pacchetto ricevuto: si tolgono."""
    out = []
    for p in packets:
        if (p["bus"], p["device"]) != key or p["transfer"] != BULK or not p["data"]:
            continue
        is_in = bool(p["endpoint"] & 0x80)
        if is_in and p["completion"]:
            d = p["data"][2:] if vid == FTDI_VID else p["data"]
            if d:
                out.append(("rx", p["t"], d))
        elif not is_in and not p["completion"]:
            out.append(("tx", p["t"], p["data"]))
    return out


def grbl_timeline(events):
    """Eventi seriali di una scheda GRBL -> lista (t, tipo, n): ("manda", byte della riga), ("ok", 0), ("errore", 0),
    ("stato", 0). Le righe si contano al carattere di fine riga; «?», «!», «~» e i comandi in tempo reale non sono
    righe. Il testo non si conserva."""
    out, tx, rx = [], bytearray(), bytearray()
    for kind, t, data in events:
        if kind == "tx":
            for b in data:
                if b in (0x3F, 0x21, 0x7E, 0x18) or b >= 0x80:
                    continue
                if b in (10, 13):
                    if tx.strip():
                        out.append((t, "manda", len(tx) + 1))
                    tx.clear()
                else:
                    tx.append(b)
        else:
            rx += data
            while True:
                i = rx.find(b"\n")
                if i < 0:
                    break
                line = bytes(rx[:i]).strip()
                del rx[:i + 1]
                while line.startswith(b"<") and b">" in line:  # stato infilato in mezzo a un'altra riga
                    out.append((t, "stato", 0))
                    line = line[line.find(b">") + 1:].strip()
                if line == b"ok":
                    out.append((t, "ok", 0))
                elif line.startswith(b"error"):
                    out.append((t, "errore", 0))
    return out


GAPS = (0.05, 0.1, 0.25, 0.5, 1.0, 2.0)


def summarize(timeline):
    """Gli stessi numeri della scatola nera dell'invio, ricavati dal cavo: così le due letture si confrontano."""
    h = lambda: [0] * (len(GAPS) + 1)  # noqa: E731

    def put(hist, v):
        for i, g in enumerate(GAPS):
            if v < g:
                hist[i] += 1
                return
        hist[-1] += 1

    s = {"mandate": 0, "confermate": 0, "errori": 0, "byte": 0, "stati": 0, "in_viaggio_max": 0,
         "in_viaggio_byte_max": 0, "in_viaggio_somma": 0, "fra_invii_max_s": 0.0, "fra_invii": h(),
         "reazione_max_s": 0.0, "reazione": h(), "risposta_max_s": 0.0, "risposta_somma_s": 0.0, "durata_s": 0.0}
    flight, last_sent, last_ack, pending_gap, t0, t1 = [], None, None, False, None, None
    for t, kind, n in timeline:
        if kind == "manda":
            t0 = t if t0 is None else t0
            t1 = t
            s["mandate"] += 1
            s["byte"] += n
            flight.append((t, n))
            s["in_viaggio_somma"] += len(flight)
            s["in_viaggio_max"] = max(s["in_viaggio_max"], len(flight))
            s["in_viaggio_byte_max"] = max(s["in_viaggio_byte_max"], sum(x[1] for x in flight))
            if last_sent is not None:
                g = t - last_sent
                put(s["fra_invii"], g)
                s["fra_invii_max_s"] = max(s["fra_invii_max_s"], g)
            if pending_gap and last_ack is not None:
                g = t - last_ack
                put(s["reazione"], g)
                s["reazione_max_s"] = max(s["reazione_max_s"], g)
                pending_gap = False
            last_sent = t
        elif kind in ("ok", "errore"):
            t1 = t
            s["confermate" if kind == "ok" else "errori"] += 1
            if flight:
                d = t - flight.pop(0)[0]
                s["risposta_somma_s"] += d
                s["risposta_max_s"] = max(s["risposta_max_s"], d)
            last_ack, pending_gap = t, True
        else:
            s["stati"] += 1
    if t0 is not None:
        s["durata_s"] = t1 - t0
    s["in_viaggio_media"] = round(s["in_viaggio_somma"] / max(s["mandate"], 1), 1)
    s["righe_al_secondo"] = round(s["confermate"] / s["durata_s"], 1) if s["durata_s"] > 0 else 0.0
    return s


def report_text(path):
    """Tutto insieme per una registrazione: apparecchi visti, quello scelto, numeri dell'invio. -> testo."""
    _h, packets = read_pcap(path)
    devs = devices(packets)
    keep = pick_laser(packets, devs)
    out = [f"Registrazione USB: {os.path.basename(path)} · {len(packets)} pacchetti · {len(devs)} apparecchi"]
    for k in keep:
        d = devs[k]
        vp = f"{d['vid']:04X}:{d['pid']:04X}" if d["vid"] is not None else "senza descrittore"
        out.append(f"Incisore: bus {k[0]} apparecchio {k[1]} · {vp} {d['name']} · {d['packets']} pacchetti")
        s = summarize(grbl_timeline(serial_events(packets, k, d["vid"])))
        if s["mandate"]:
            out.append(f"  righe mandate {s['mandate']} · confermate {s['confermate']} · errori {s['errori']} · "
                       f"{s['righe_al_secondo']:g} righe/s · durata {s['durata_s']:.1f} s")
            out.append(f"  righe in viaggio: media {s['in_viaggio_media']:g}, massimo {s['in_viaggio_max']} "
                       f"({s['in_viaggio_byte_max']} byte)")
            out.append(f"  tempo fra una riga e la successiva: massimo {s['fra_invii_max_s']:.2f} s · reazione del "
                       f"programma: massimo {s['reazione_max_s']:.2f} s · risposta della scheda: massimo "
                       f"{s['risposta_max_s']:.2f} s")
        else:
            out.append("  nessuna riga di testo riconosciuta (non è una scheda GRBL: per la K40 servono i conti dei "
                       "pacchetti, da fare)")
    if not keep:
        out.append("Incisore non riconosciuto: scegliere l'apparecchio a mano.")
    return "\n".join(out) + "\n"


# ============================================================================ avvio e arresto di USBPcap (Windows)
def find_usbpcapcmd(env=None):
    """Il percorso di USBPcapCMD.exe, o None se USBPcap non è installato."""
    env = os.environ if env is None else env
    for base in (env.get("ProgramFiles"), env.get("ProgramW6432"), env.get("ProgramFiles(x86)")):
        if base:
            p = os.path.join(base, "USBPcap", "USBPcapCMD.exe")
            if os.path.isfile(p):
                return p
    return None


def parse_interfaces(text):
    """L'uscita di «USBPcapCMD --extcap-interfaces» -> ['\\\\.\\USBPcap1', …] (uno per ogni radice USB del PC)."""
    out = []
    for line in str(text or "").splitlines():
        k = line.find("{value=")
        if line.startswith("interface") and k >= 0:
            v = line[k + 7:line.find("}", k)]
            if v and v not in out:
                out.append(v)
    return out


def capture_args(exe, interface, out_path):
    """La riga di comando di una registrazione: tutti gli apparecchi di quella radice (il filtro si fa dopo, sul
    file), con i descrittori degli apparecchi già collegati."""
    return [exe, "-d", interface, "-o", out_path, "-A", "--inject-descriptors"]


class Recorder:
    """Una registrazione: un processo di USBPcapCMD per ogni radice USB. start() / stop() -> file grezzi.
    I file grezzi contengono TUTTO il traffico USB del PC: vanno passati a finish(), che tiene solo l'incisore e li
    cancella."""

    def __init__(self, exe, folder, popen=subprocess.Popen, run=subprocess.run):
        self.exe, self.folder, self._popen, self._run = exe, folder, popen, run
        self.procs, self.raw = [], []

    def interfaces(self):
        r = self._run([self.exe, "--extcap-interfaces"], capture_output=True, text=True, timeout=15)
        return parse_interfaces(getattr(r, "stdout", ""))

    def start(self, name="registrazione"):
        if sys.platform != "win32" and self._popen is subprocess.Popen:
            raise OSError("la registrazione USB per ora c'è solo su Windows")
        os.makedirs(self.folder, exist_ok=True)
        for n, itf in enumerate(self.interfaces(), 1):
            path = os.path.join(self.folder, f"{name}-grezzo-{n}.pcap")
            self.procs.append(self._popen(capture_args(self.exe, itf, path)))
            self.raw.append(path)
        if not self.procs:
            raise OSError("USBPcap non ha trovato nessuna radice USB (va riavviato il PC dopo l'installazione?)")
        return list(self.raw)

    def stop(self, wait=10.0):
        for p in self.procs:
            try:
                p.terminate()
            except OSError:
                pass
        for p in self.procs:
            try:
                p.wait(timeout=wait)
            except Exception:  # noqa: BLE001
                pass
        self.procs = []
        return list(self.raw)

    def finish(self, out_path, keep=None):
        """Dai file grezzi al file da tenere: solo l'incisore. I grezzi si cancellano SEMPRE, anche se qualcosa va
        storto o l'incisore non si riconosce. -> (file scritto o None, testo di riassunto)."""
        written, notes = None, []
        try:
            for raw in self.raw:
                if not os.path.isfile(raw) or os.path.getsize(raw) <= 24:
                    continue
                _h, packets = read_pcap(raw)
                k = pick_laser(packets) if keep is None else [x for x in keep if x in devices(packets)]
                if not k:
                    continue
                if written is None:
                    kept, dropped = filter_pcap(raw, out_path, k)
                    written = out_path
                    notes.append(f"tenuti {kept} pacchetti dell'incisore, buttati {dropped} di altri apparecchi")
                else:
                    notes.append("un secondo incisore su un'altra radice USB: non tenuto")
        finally:
            for raw in self.raw:
                try:
                    os.remove(raw)
                except OSError:
                    pass
            self.raw = []
        if written is None:
            return None, "Incisore non riconosciuto nella registrazione: niente è stato salvato."
        return written, report_text(written) + "\n".join(notes) + "\n"
