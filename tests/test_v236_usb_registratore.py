# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Prove del registratore USB su registrazioni finte, costruite secondo il formato pubblico di USBPcap
(intestazione pcap, tipo 249, intestazione di pacchetto da 27 byte). Non sostituiscono la prova su un PC vero."""
import os
import struct
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# il modulo si carica da solo, senza il resto del programma (non ha bisogno di Qt)
sys.path.insert(0, os.path.join(ROOT, "freelasercut"))
import usbrec as u  # noqa: E402

results = []
TMP = tempfile.mkdtemp()


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


def rec(t, bus, dev, ep, transfer, completion, data=b"", stage=None):
    hlen = 28 if transfer == u.CONTROL else 27
    body = struct.pack("<HQIHBHHBBI", hlen, 1, 0, 9, 1 if completion else 0, bus, dev, ep, transfer, len(data))
    if transfer == u.CONTROL:
        body += bytes([stage if stage is not None else 1])
    body += data
    sec, usec = int(t), int(round((t - int(t)) * 1e6))
    return struct.pack("<IIII", sec, usec, len(body), len(body)) + body


HEAD = struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, u.LINKTYPE_USBPCAP)


def descr(vid, pid):
    return bytes([0x12, 0x01, 0x10, 0x01, 0xFF, 0, 0, 8]) + struct.pack("<HH", vid, pid) + bytes([0x64, 0x02, 0, 2, 0, 1])


def scrivi(nome, records):
    p = os.path.join(TMP, nome)
    with open(p, "wb") as fh:
        fh.write(HEAD + b"".join(records))
    return p


def lavoro(dev, righe, finestra, rt, ftdi=False, stallo=None):
    """Traffico di un programma che tiene `finestra` righe in viaggio verso una scheda che risponde ogni rt secondi."""
    out, t, sent, acked = [], 10.0, 0, 0
    while acked < righe:
        while sent < righe and sent - acked < finestra:
            if stallo and sent == stallo[0]:
                t += stallo[1]
            out.append(rec(t, 1, dev, 0x02, u.BULK, False, b"X%d.123 S1000\n" % (sent % 90)))
            out.append(rec(t + 0.0002, 1, dev, 0x02, u.BULK, True))  # conferma dell'adattatore: senza dati
            sent += 1
        t += rt
        risposta = b"ok\r\n"
        if acked % 50 == 49:
            risposta = b"<Run|MPos:1.000,2.000,0.000|FS:9500,300>\r\nok\r\n"
        out.append(rec(t, 1, dev, 0x82, u.BULK, True, (b"\x01\x60" if ftdi else b"") + risposta))
        acked += 1
    return out


# ------------------------------------------------------------------ A. lettura e apparecchi
tastiera = [rec(10.0 + i * 0.03, 1, 3, 0x81, 1, True, bytes([0, 0, 4 + i % 20, 0, 0, 0, 0, 0])) for i in range(200)]
base = [rec(9.0, 1, 5, 0x80, u.CONTROL, True, descr(0x1A86, 0x7523), stage=1),
        rec(9.0, 1, 3, 0x80, u.CONTROL, True, descr(0x046D, 0xC31C), stage=1)]
f1 = scrivi("uno.pcap", base + lavoro(5, 400, 9, 0.004) + tastiera)
head, pk = u.read_pcap(f1)
devs = u.devices(pk)
check("A0 la registrazione si legge: 2 apparecchi, con VID e PID dal descrittore", len(devs) == 2
      and (devs[(1, 5)]["vid"], devs[(1, 5)]["pid"]) == (0x1A86, 0x7523) and devs[(1, 3)]["vid"] == 0x046D, devs)
check("A1 l'incisore è riconosciuto (CH340), la tastiera no", u.pick_laser(pk, devs) == [(1, 5)]
      and "CH340" in devs[(1, 5)]["name"])
for nome, dati in (("vuoto.pcap", b""), ("altro.pcap", struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1)),
                   ("ng.pcap", b"\x0a\x0d\x0d\x0a" + bytes(40))):
    p = os.path.join(TMP, nome)
    open(p, "wb").write(dati)
    try:
        u.read_pcap(p)
        ok = False
    except ValueError:
        ok = True
    check(f"A2 file che non è una registrazione USB ({nome}): rifiutato con un errore chiaro", ok)
tronco = os.path.join(TMP, "tronco.pcap")
open(tronco, "wb").write(open(f1, "rb").read()[:-7])
check("A3 file troncato a metà dell'ultimo pacchetto: si legge il resto", len(u.read_pcap(tronco)[1]) == len(pk) - 1)

# ------------------------------------------------------------------ B. filtro: solo l'incisore
f2 = os.path.join(TMP, "filtrato.pcap")
tenuti, buttati = u.filter_pcap(f1, f2, [(1, 5)])
_h, pk2 = u.read_pcap(f2)
check("B0 nel file filtrato restano solo i pacchetti dell'incisore", tenuti == len(pk2) and buttati == 201
      and {(p["bus"], p["device"]) for p in pk2} == {(1, 5)}, (tenuti, buttati))
grezzo = open(f2, "rb").read()
check("B1 nessun byte della tastiera nel file filtrato", not any(p["raw"] in grezzo for p in pk if p["device"] == 3))
check("B2 i pacchetti tenuti sono identici agli originali, nello stesso ordine",
      [p["raw"] for p in pk2] == [p["raw"] for p in pk if p["device"] == 5])
try:
    u.filter_pcap(f1, os.path.join(TMP, "no.pcap"), [])
    ok = False
except ValueError:
    ok = True
check("B3 senza un apparecchio da tenere non scrive niente", ok and not os.path.exists(os.path.join(TMP, "no.pcap")))

# ------------------------------------------------------------------ C. righe e tempi dal cavo
tl = u.grbl_timeline(u.serial_events(pk, (1, 5), 0x1A86))
s = u.summarize(tl)
check("C0 400 righe mandate, 400 confermate, 8 stati; il testo non resta", (s["mandate"], s["confermate"], s["stati"])
      == (400, 400, 8) and all(isinstance(x[2], int) for x in tl), (s["mandate"], s["confermate"], s["stati"]))
check("C1 righe in viaggio: massimo 9; 250 righe/s", s["in_viaggio_max"] == 9 and abs(s["righe_al_secondo"] - 250) < 2,
      (s["in_viaggio_max"], s["righe_al_secondo"]))
check("C2 nessun buco e reazione del programma immediata", s["fra_invii_max_s"] < 0.005 and s["reazione_max_s"] < 0.001)
# due programmi a confronto: finestra 9 con una fermata di 0,7 s contro finestra 75 senza fermate
fa = scrivi("a.pcap", base[:1] + lavoro(5, 600, 9, 0.004, stallo=(300, 0.7)))
fb = scrivi("b.pcap", base[:1] + lavoro(5, 600, 75, 0.004))
sa = u.summarize(u.grbl_timeline(u.serial_events(u.read_pcap(fa)[1], (1, 5))))
sb = u.summarize(u.grbl_timeline(u.serial_events(u.read_pcap(fb)[1], (1, 5))))
check("C3 il confronto fra due programmi si vede dai numeri: 9 righe in viaggio e una fermata di 0,7 s contro 75 e "
      "nessuna", sa["in_viaggio_max"] == 9 and sb["in_viaggio_max"] == 75 and abs(sa["reazione_max_s"] - 0.7) < 0.01
      and sb["reazione_max_s"] < 0.001 and sa["fra_invii"][4] == 1, (sa["in_viaggio_max"], sb["in_viaggio_max"],
                                                                      sa["reazione_max_s"]))
ff = scrivi("ftdi.pcap", [rec(9.0, 1, 7, 0x80, u.CONTROL, True, descr(0x0403, 0x6001))] + lavoro(7, 100, 9, 0.004, ftdi=True))
pf = u.read_pcap(ff)[1]
sf = u.summarize(u.grbl_timeline(u.serial_events(pf, (1, 7), 0x0403)))
check("C4 adattatore FTDI: i due byte di stato davanti alle risposte si tolgono", (sf["mandate"], sf["confermate"])
      == (100, 100), (sf["mandate"], sf["confermate"]))
fs = scrivi("senza.pcap", lavoro(9, 60, 9, 0.004) + tastiera)
ps = u.read_pcap(fs)[1]
check("C5 senza descrittore: l'incisore si riconosce da come parla («ok», stati), la tastiera no",
      u.pick_laser(ps) == [(1, 9)])
fk = scrivi("solo-tastiera.pcap", base[1:] + tastiera)
check("C6 solo tastiera: nessun incisore", u.pick_laser(u.read_pcap(fk)[1]) == [])
txt = u.report_text(f1)
check("C7 riassunto leggibile, senza righe di G-code", "righe mandate 400" in txt and "1A86:7523" in txt
      and "S1000" not in txt, txt)

# ------------------------------------------------------------------ D. USBPcap: comandi, avvio, arresto, pulizia
exe_dir = os.path.join(TMP, "PF", "USBPcap")
os.makedirs(exe_dir)
exe = os.path.join(exe_dir, "USBPcapCMD.exe")
open(exe, "w").write("")
check("D0 USBPcapCMD trovato nella cartella dei programmi; assente = None", u.find_usbpcapcmd({"ProgramFiles":
      os.path.join(TMP, "PF")}) == exe and u.find_usbpcapcmd({"ProgramFiles": os.path.join(TMP, "niente")}) is None)
EXT = ("extcap {version=1.5.4.0}{help=http://desowin.org/usbpcap/}\n"
       "interface {value=\\\\.\\USBPcap1}{display=USBPcap1}\ninterface {value=\\\\.\\USBPcap2}{display=USBPcap2}\n")
check("D1 elenco delle radici USB letto dall'uscita di USBPcapCMD", u.parse_interfaces(EXT) == ["\\\\.\\USBPcap1",
                                                                                               "\\\\.\\USBPcap2"])
check("D2 riga di comando: tutta la radice, con i descrittori", u.capture_args("x.exe", "\\\\.\\USBPcap1", "f.pcap")
      == ["x.exe", "-d", "\\\\.\\USBPcap1", "-o", "f.pcap", "-A", "--inject-descriptors"])


class FintoProc:
    vivi = []

    def __init__(self, args):
        self.args, self.fermato = args, False
        FintoProc.vivi.append(self)

    def terminate(self):
        self.fermato = True

    def wait(self, timeout=None):
        return 0


class R:
    stdout = EXT


cart = os.path.join(TMP, "reg")
r = u.Recorder(exe, cart, popen=FintoProc, run=lambda *a, **k: R())
raw = r.start("prova")
check("D3 start: un processo per radice USB, file grezzi nella cartella scelta", len(FintoProc.vivi) == 2
      and len(raw) == 2 and all(p.startswith(cart) for p in raw) and FintoProc.vivi[0].args[2] == "\\\\.\\USBPcap1")
open(raw[0], "wb").write(open(f1, "rb").read())  # radice 1: incisore + tastiera
open(raw[1], "wb").write(open(fk, "rb").read())  # radice 2: solo tastiera
r.stop()
check("D4 stop: tutti i processi fermati", all(p.fermato for p in FintoProc.vivi))
out = os.path.join(cart, "stella-flc.pcap")
scritto, testo = r.finish(out)
check("D5 finish: resta un file solo con l'incisore, e il riassunto", scritto == out
      and {(p["bus"], p["device"]) for p in u.read_pcap(out)[1]} == {(1, 5)} and "righe mandate 400" in testo, testo)
check("D6 i file grezzi (con tutto il traffico del PC) sono cancellati", not any(os.path.exists(p) for p in raw))
FintoProc.vivi.clear()
r2 = u.Recorder(exe, cart, popen=FintoProc, run=lambda *a, **k: R())
raw2 = r2.start("solo-tastiera")
for p in raw2:
    open(p, "wb").write(open(fk, "rb").read())
r2.stop()
scritto2, testo2 = r2.finish(os.path.join(cart, "niente.pcap"))
check("D7 incisore non riconosciuto: niente salvato, grezzi cancellati lo stesso", scritto2 is None
      and "niente è stato salvato" in testo2 and not any(os.path.exists(p) for p in raw2)
      and not os.path.exists(os.path.join(cart, "niente.pcap")))
r3 = u.Recorder(exe, cart, popen=FintoProc, run=lambda *a, **k: type("V", (), {"stdout": ""})())
try:
    r3.start()
    ok = False
except OSError:
    ok = True
check("D8 nessuna radice USB trovata: errore chiaro, nessun processo", ok and not r3.procs)

n_ok = sum(results)
print(f"\n{n_ok}/{len(results)} superati")
sys.exit(0 if n_ok == len(results) else 1)
