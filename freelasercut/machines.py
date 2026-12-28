# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Riconoscimento della macchina collegata (senza interfaccia: si prova anche col simulatore).

Tre livelli di indizi, dal più debole al più forte:
1. la porta USB: VID/PID dicono il chip ponte (CH340, CP210x, FTDI, ESP32 nativo) e quindi il driver;
2. il messaggio di avvio e $I: famiglia del firmware (GRBL 1.1, grblHAL, FluidNC, Grbl_ESP32),
   firmware del produttore (es. "LGT V1.2.3" = Longer), scheda, buffer di ricezione;
3. $$: area di lavoro ($130/$131), scala di potenza ($30), modalità laser ($32), homing ($22).

identify() mette insieme gli indizi e propone nome, profilo di partenza e avvisi.
probe() apre la porta, trova la velocità giusta e legge banner, $I e $$ (la porta deve essere libera).
"""
import math
import os
import sys
import re
import time
from dataclasses import dataclass, field

from .profile import MachineProfile
from freelasercut.i18n import tr  # noqa: E402

# chip ponte USB-seriale: (VID, PID) -> (nome, famiglia driver).  PID None = qualsiasi.
USB_CHIPS = {
    (0x1A86, 0x7523): ("CH340", "wch"),
    (0x1A86, 0x7522): ("CH340K", "wch"),
    (0x1A86, 0x5523): ("CH341", "wch"),
    (0x1A86, 0x55D3): ("CH343", "wch"),
    (0x1A86, 0x55D4): ("CH9102", "wch"),
    (0x10C4, 0xEA60): ("CP2102/CP2104", "silabs"),
    (0x10C4, 0xEA70): ("CP2105", "silabs"),
    (0x0403, 0x6001): ("FT232R", "ftdi"),
    (0x0403, 0x6015): ("FT231X", "ftdi"),
    (0x303A, None): (tr("ESP32 (USB nativo)"), "native"),
    (0x2341, None): ("Arduino", "arduino"),
    (0x2A03, None): ("Arduino", "arduino"),
}

DRIVERS = {
    "wch": (tr("Driver WCH CH34x (CH340/CH341/CH9102)"), "https://www.wch-ic.com/downloads/CH341SER_EXE.html"),
    "silabs": (tr("Driver Silicon Labs CP210x"), "https://www.silabs.com/developers/usb-to-uart-bridge-vcp-drivers"),
    "ftdi": (tr("Driver FTDI VCP"), "https://ftdichip.com/drivers/vcp-drivers/"),
    "native": (tr("Driver USB seriale di Windows (già incluso)"), ""),
    "arduino": (tr("Driver Arduino (incluso nell'IDE Arduino)"), "https://www.arduino.cc/en/software"),
}

# parole chiave nel banner/$I -> produttore
VENDORS = (
    ("Longer", ("LGT", "LONGER")),
    ("Ortur", ("ORTUR",)),
    ("Sculpfun", ("SCULPFUN",)),
    ("Atomstack", ("ATOMSTACK",)),
    ("Two Trees", ("TWOTREES", "TWO TREES")),
    # CV40 = Falcon A1 ($I); 0.23.5 (rapporto 9917): il Falcon A1 Pro (grblHAL) scrive «[BOARD:A1 Pro Laser Master]»
    ("Creality", ("CREALITY", "CV40-MASTER", "CV40PRO", "CV40MINI", "FALCON A1", "A1 PRO LASER MASTER")),
    ("NEJE", ("NEJE",)),
    ("Comgrow", ("COMGROW",)),
    ("Acmer", ("ACMER",)),
    ("AlgoLaser", ("ALGO_LASER", "ALGOLASER", "ALGO LASER")),
    ("SainSmart", ("GENMITSU", "SAINSMART", "JINSOKU")),
    # 0.23.15: prima di Makerbase. La T1-P vera della richiesta LASER-40DC scrive «[MSG:Using machine:SC T1 P]»
    ("Artilume", ("ARTILUME", "MACHINE:SC T1")),
    ("Makerbase", ("MKS DLC", "MKS_DLC", "MKSDLC", "DLC32")),
    ("OMTech", ("OMTECH",)),  # 0.23.9
    ("SWIITOL", ("SWIITOL",)),  # 0.23.9  # scheda montata su tanti laser e telai fai-da-te
    ("Carverall", ("CARVERALL",)),  # 0.23.11: «[MSG:Using machine:Carverall K15 Pro _C_V02]» (LASER-8E0D)
    ("Mecpow", ("MECPOW",)),
    ("iKier", ("IKIER",)),  # 0.23.12
    ("ATEZR", ("ATEZR",)),  # 0.23.13
)

# 0.18.16: 460800 è la velocità del profilo ufficiale dell'Atomstack Swift
_BAUDS = (115200, 250000, 230400, 460800, 57600, 38400, 9600)

# Incisori a diodo GRBL più diffusi: valori di targa per partire subito, anche senza la macchina collegata.
# Quando la colleghi, area di lavoro, scala di potenza, velocità e buffer si rileggono dalla scheda ($$, $I).
# (nome, produttore, area X, area Y mm, potenza ottica indicativa, velocità massima mm/min)
CATALOG = (
    ("Longer B1 40W", "Longer", 450, 440, "44–48 W", 36000),
    ("Longer B1 20W / 30W", "Longer", 450, 440, "20–30 W", 36000),
    # 0.13.5: la pagina ufficiale Longer distingue le aree (10W 400 × 400, 20W 400 × 365) e dà 10.000 mm/min
    ("Longer Ray5 10W", "Longer", 400, 400, "10 W", 10000),
    ("Longer Ray5 20W", "Longer", 365, 365, "20 W", 10000),
    ("Ortur Laser Master 3 (10W)", "Ortur", 400, 400, "10 W", 20000),
    ("Ortur Laser Master 3 (20W / 40W)", "Ortur", 400, 380, "20–40 W", 20000),
    ("Ortur Laser Master 2 Pro S2", "Ortur", 400, 430, "5–10 W", 10000),
    ("xTool D1 Pro", "xTool", 430, 390, "10–40 W", 24000),
    ("Atomstack A10 Pro V2", "Atomstack", 410, 380, "10 W", 24000),
    # 0.23.11 (Ale, 2/12: «Atomstack A10 V2 ce lo abbiamo? Aggiungi quelle che non abbiamo»). Serie «Maker» V2, macchine
    # diverse dalla A10 Pro V2, con lo stesso manuale per A5 V2 e A10 V2 (manuale ufficiale nella pagina dei download
    # Atomstack, SOURCES). La pagina del prodotto non è più pubblicata: area 400 × 400 mm e 24000 mm/min vengono dalle
    # schede dei rivenditori (uguali fra loro), potenza ottica 5,5–6 W (A5 V2) e 10–12 W (A10 V2). Alla connessione
    # valgono area e velocità lette dalla scheda. USB con chip CH340. Nessuna macchina vera provata: la nota lo dice.
    ("Atomstack Maker A10 V2", "Atomstack", 400, 400, "10–12 W", 24000),
    ("Atomstack Maker A5 V2", "Atomstack", 400, 400, "5,5–6 W", 24000),
    ("Atomstack X20 Pro / S20 Pro / A20 Pro", "Atomstack", 400, 400, "20 W", 20000),
    # 0.22.4: chiesto da un utente (rapporto del 23/11/2026). Pagina ufficiale Atomstack (SOURCES, letta il 23/11/2026):
    # 33 W ottici, 455 nm, fuoco fisso, spot 0,08 × 0,1 mm, area 400 × 400 (nella tabella «410*400»); la velocità
    # massima non è dichiarata. 6000 mm/min è il valore letto dalla scheda ($110 e $111) su due X30 Pro veri (rapporti
    # del 18/11 e del 23/11/2026), che dicono anche 400 × 400 ($130 e $131).
    ("Atomstack X30 Pro / S30 Pro / A30 Pro", "Atomstack", 400, 400, "33 W", 6000),
    ("Atomstack X40 Pro / S40 Pro / A40 Pro", "Atomstack", 400, 400, "40 W", 20000),
    ("Sculpfun S9", "Sculpfun", 410, 420, "5,5 W", 10000),
    ("Sculpfun S10", "Sculpfun", 410, 400, "10 W", 10000),
    # 0.23.7 (Ale, 29/11): era 25000. La scheda della serie S30 esce di fabbrica con $110/$111 = 6000 mm/min (tabella
    # delle impostazioni di diode-laser-wiki.com e risposte vere di una scheda con il firmware S30 del 03/09/2023,
    # github.com/djwmarcx/sculpfun-32bit-fluidnc): 25000 era più di quattro volte quello che la scheda accetta.
    ("Sculpfun S30 / S30 Pro / S30 Pro Max", "Sculpfun", 410, 400, "5–20 W", 6000),
    ("Creality Falcon 10W", "Creality", 400, 415, "10 W", 10000),
    ("Creality Falcon2 22W / 40W", "Creality", 400, 415, "22–40 W", 25000),
    ("Two Trees TS2", "Two Trees", 450, 450, "10–20 W", 10000),
    # 0.23.19 (LASER-20261219-0910-CA17): la TS2 da 20 W ha un'area diversa da quella da 10 W. L'utente, sulla sua
    # macchina, 410 × 410 mm; così anche le schede dei rivenditori (TS2-20W «410*410mm»). La tabella della pagina
    # ufficiale TwoTrees UK (SOURCES, letta il 20/12/2026) scrive invece «Engraving Area 450*410mm» per la TS2-20W:
    # qui 410 × 410, la più prudente fra le due (un'area più piccola del vero non porta la testa contro i bordi);
    # «Leggi dalla macchina» legge quella vera. 10.000 mm/min (stessa tabella). Asse Z motorizzato per il fuoco.
    ("Two Trees TS2 20W", "Two Trees", 410, 410, "20 W", 10000),
    ("Two Trees TTS-55 Pro", "Two Trees", 300, 300, "5,5 W", 6000),
    ("Comgrow Z1", "Comgrow", 400, 410, "5–10 W", 10000),
    ("Acmer S1 (2,5W / 3,5W / 6W)", "Acmer", 130, 130, "2,5–6 W", 10000),
    # 0.12.0: valori presi dalle pagine ufficiali dei produttori (fonti in SOURCES, lette il 03/11/2026).
    # Dove il produttore non dice la velocità massima metto 20000 mm/min: alla connessione vale quella della scheda.
    ("Ortur Aufero Laser 1 (AL1)", "Ortur", 180, 180, "1,6–5,5 W", 5000),
    ("Ortur Aufero Laser 2 (AL2)", "Ortur", 390, 390, "1,6–5,5 W", 10000),
    ("Sculpfun SF-A9 40W", "Sculpfun", 400, 400, "20–40 W", 36000),
    ("Sculpfun iCube Pro Max 10W", "Sculpfun", 120, 120, "10 W", 10000),
    ("Sculpfun iCube Ultra 12W", "Sculpfun", 150, 150, "12 W", 10000),
    ("Atomstack A5 Pro", "Atomstack", 410, 400, "5–5,5 W", 10000),
    # 0.18.1: area 381 × 305 con X = 381 (la scheda del Falcon A1 risponde $130=381, $131=305); prima era invertita
    ("Creality Falcon A1 10W", "Creality", 381, 305, "10 W", 36000),
    # 0.20.7: Falcon A1 Pro 20W (domanda da YouTube): area 358 × 268 mm, 600 mm/s, stessa famiglia del Falcon A1
    ("Creality Falcon A1 Pro 20W", "Creality", 358, 268, "20 W", 36000),
    # 0.23.19 (LASER-20261220-2211-F912): Falcon A1C, moduli da 5 W, 10 W e IR 1,2 W. Pagina ufficiale e FAQ della wiki
    # Creality (SOURCES, lette il 20/12/2026): area 150 × 150 mm, altezza 148 mm, fino a 15.000 mm/min. La scheda vera
    # del rapporto risponde $130 = $131 = 150, $110 = $111 = 20000, $32 = 1, e non scrive la marca ([VER:1.1f.20220810:]):
    # con quella scheda prima veniva presa per una Sculpfun iCube Ultra (stessa area); ora le due si propongono insieme
    # e si sceglie. Velocità: quella dichiarata, più bassa di quella della scheda.
    ("Creality Falcon A1C (5W / 10W)", "Creality", 150, 150, "5–10 W", 15000),
    ("Creality Falcon2 Pro 22W / 40W", "Creality", 400, 415, "22–40 W", 20000),
    ("Creality Falcon2 Pro 60W", "Creality", 400, 400, "60 W", 20000),
    ("Two Trees TTS-10 Pro", "Two Trees", 300, 300, "10 W", 30000),
    ("Two Trees TTS-20 Pro", "Two Trees", 418, 418, "20 W", 30000),
    ("AlgoLaser Alpha 22W", "AlgoLaser", 400, 400, "22 W", 20000),
    ("AlgoLaser Alpha MK2 20W", "AlgoLaser", 400, 410, "20 W", 20000),
    ("AlgoLaser Alpha MK2 40W", "AlgoLaser", 400, 386, "40 W", 20000),
    ("AlgoLaser Delta 22W", "AlgoLaser", 440, 415, "22 W", 30000),
    ("Genmitsu Jinsoku LC-40", "SainSmart", 395, 365, "5–10 W", 10200),
    ("Genmitsu L8 20W", "SainSmart", 400, 400, "20 W", 40000),
    ("Genmitsu L8 40W", "SainSmart", 390, 390, "40 W", 40000),
    ("Genmitsu LE5040", "SainSmart", 500, 400, "5,5 W", 10000),
    # 0.23.18: chiesto da un utente (LASER-20261216-2248-EC21). Pagina ufficiale SainSmart (SOURCES, letta il 17/12/2026):
    # area 200 × 150 mm, moduli da 2,5 / 5 / 10 W, Wi-Fi e USB seriale. Velocità: la pagina dice 5000 mm/min nel testo e
    # 7000 nella tabella: si tiene la più bassa. La pagina dei documenti SainSmart propone il pacchetto GRBL.
    ("Genmitsu Kortek 2,5W / 5W / 10W", "SainSmart", 200, 150, "2,5–10 W", 5000),
    ("Longer Ray5 5W", "Longer", 400, 400, "5,5 W", 10000),
    # scheda di controllo, non una macchina: l'area vera si legge dalla scheda ($130/$131) collegandola
    ("Scheda Makerbase MKS DLC32", "Makerbase", 400, 400, "", 10000),
    # 0.13.4: dati controllati due volte, in modo indipendente, sulle pagine ufficiali (SOURCES). Se i due lati
    # dichiarati sono diversi e il produttore non dice quale è X, si usa il più piccolo per tutti e due (AREA_NOTE):
    # la testa non va mai contro il telaio, e collegando la macchina l'area vera si legge dalla scheda.
    ("Mecpow X3 5W", "Mecpow", 400, 400, "5 W", 10000),
    ("Mecpow X3 Pro 10W", "Mecpow", 400, 400, "10 W", 10000),
    ("Mecpow X4 22W / X4 Pro 22W", "Mecpow", 400, 400, "22 W", 22000),
    ("Mecpow X4 Pro 40W", "Mecpow", 398, 398, "20–40 W", 30000),
    ("Mecpow X5 Pro 33W", "Mecpow", 600, 600, "33 W", 28000),
    # 0.23.12: chiesto da un utente (rapporto del 3/12/2026). Stesso telaio dell'X5 Pro con la testa da 22 W. La
    # pagina ufficiale Mecpow oggi elenca solo l'X5 Pro 33W, quindi niente voce in SOURCES: 22 W, 600 × 600 mm,
    # 28000 mm/min, punto 0,08 × 0,10 mm, finecorsa su X e Y e pompa dell'aria comandata dal programma vengono dalla
    # scheda di un rivenditore (geekbuying.com, «Mecpow X5 22W», letta il 4/12/2026) e la nota del modello lo dice.
    # La scheda non distingue i due moduli: il riconoscimento propone l'X5 Pro 33W e lascia la scelta (FAMILIES).
    ("Mecpow X5 22W", "Mecpow", 600, 600, "22 W", 28000),
    # 0.23.12: chiesto da Francesco (email del 4/12/2026), che lo usa con FreeLaserCut. Dal manuale d'uso del produttore
    # («IKIER X5/X10/X20 PRO Laser Engraver User Manual», F03-0299-0AA1, Shenzhen Ikier Technologies; copie su
    # manualslib.com n. 3677443 e manuals.plus, lette il 5/12/2026): diodo da 5 W, area 410 × 380 mm, punto
    # 0,06 × 0,06 mm, cavo USB-C. Il manuale non dice velocità massima né firmware: che parli GRBL lo dicono l'uso di
    # Francesco e i programmi per schede GRBL elencati in una copia del manuale; 10000 mm/min è il valore generico e
    # la nota lo dice. Non c'è una pagina ufficiale del prodotto: niente voce in SOURCES. Stessa area della Atomstack
    # A10 Pro V2: una scheda che non dice la marca non può distinguerle, e il riconoscimento lascia scegliere.
    ("iKier X5 Pro 5W", "iKier", 410, 380, "5 W", 10000),
    # 0.23.13: chiesto da un utente (LASER-20261206-1753-7695, «Atezr 20W», 430 × 430 mm). Il modello da 20 W con
    # quell'area è il P20 Plus. Dal comunicato del produttore (PR Newswire, «Atezr Announces Launch of P20 PLUS 20W»,
    # letto il 7/12/2026): area 430 × 430 mm, punto 0,08 × 0,06 mm, scheda a 32 bit. Il manuale d'uso (copia su
    # manuals.plus, ASIN B0BL7M51DV) elenca fra i programmi da usare quelli per schede GRBL: la scheda parla GRBL. La velocità
    # massima non è dichiarata in una scheda tecnica (solo in un grafico pubblicitario): 10000 mm/min, prudente, e la
    # nota lo dice. Nessuna pagina ufficiale del prodotto raggiungibile: niente voce in SOURCES.
    # 0.23.17 (regola delle fonti: il più basso fra produttore e scheda vera): la scheda di una macchina vera
    # (rapporto 19D8, 13/12/2026) risponde $110 = $111 = 24500 mm/min; il produttore (PR Newswire, 2022) dichiara
    # 24.800. Prima era 10000, prudente perché non c'era una fonte. «Provata da un utente».
    ("ATEZR P20 Plus 20W", "ATEZR", 430, 430, "20 W", 24500),
    # 0.23.17 (LASER-20261212-1123-294C, «provata da un utente»): iKier K1 Pro Max 48W. Scheda vera: [VER:1.1h.20230501:],
    # [OPT:VNZHDL+I,254,2048], $130 = $131 = 410, $110 = 50000, $111 = 20000, $120 = 4000, $121 = 1000, $30 = 1000,
    # $32 = 1, $22 = 1. Pagina del produttore (SOURCES, letta il 14/12/2026): area 410 × 410 mm, laser 44–48 W, punto
    # 0,1 × 0,15 mm (48 W), fino a 900 mm/s. Velocità = la più bassa fra X e Y della scheda (20000), accelerazione =
    # la più bassa ($121 = 1000). La scheda non scrive la marca: solo dall'elenco (SOLO_ELENCO).
    ("iKier K1 Pro Max 48W", "iKier", 410, 410, "44–48 W", 20000),
    # 0.23.19 (LASER-20261219-1011-EB74, «dati del produttore»): iKier K1 Pro 24W. Pagina ufficiale ikier.com (SOURCES,
    # letta il 19/12/2026), «Tech Specs»: «Model: K1 Pro 24W», «Engraving Size: 410mm*410mm», «Laser Power: 22-24W»,
    # «Spot Size: 0.08mm*0.06mm», fino a 800 mm/s (l'utente scrive 400 × 400). Stesse misure esterne della K1 Pro Max
    # (650 × 750 × 222 mm). Nessun dato di una scheda vera: velocità come quella letta sulla scheda della K1 Pro Max
    # (20000, la più bassa fra X e Y), più prudente degli 800 mm/s dichiarati. SOLO_ELENCO.
    ("iKier K1 Pro 24W", "iKier", 410, 410, "22–24 W", 20000),
    # 0.23.17 (LASER-20261213-1438-AB51, «dati del produttore»): Atomstack A12 Pro 12W, venduta anche come X12 Pro
    # (stessa pagina «A12/X12 PRO»). Pagina del produttore dell'X12 Pro (SOURCES, letta il 14/12/2026): area
    # 365 × 305 mm, 10–12 W, punto 0,06 × 0,06 mm; manuale d'uso (copia su manuals.plus): fino a 600 mm/s. Attenzione:
    # l'indirizzo «atomstack-a12-pro» oggi apre la pagina della Swift (300 × 300): non è questa macchina. Nessuna scheda
    # vera vista: solo elenco (stessa area della SWIITOL E18 PRO, che resta riconosciuta).
    ("Atomstack A12 Pro 12W", "Atomstack", 365, 305, "12 W", 36000),
    # 0.17.2: richiesta da un utente; dati dalle pagine ufficiali Mecpow (SOURCES), lette il 07/11/2026
    ("Mecpow X3S 7W", "Mecpow", 360, 360, "7 W", 10000),
    ("Mecpow X3S 12W", "Mecpow", 360, 360, "12 W", 10000),
    ("Longer Ray5 Mini", "Longer", 130, 130, "2,5–3,5 W", 12000),
    ("Creality CR-Laser Falcon 5W", "Creality", 400, 400, "5 W", 10000),
    ("Atomstack A70 Max", "Atomstack", 800, 800, "35–70 W", 24000),
    # 0.17.14: richiesto da un utente. Area, velocità della porta, scala di potenza e correzione della scansione dai
    # profili ufficiali Acmer della microSD (cartella «TF Card Data» del sito acmerlaser.com, file ACMER P3 *.lbdev,
    # letti l'08/11/2026); velocità massima e spot dalla pagina ufficiale del P3 (800 mm/s = 48.000 mm/min)
    ("Acmer P3 24W", "Acmer", 400, 400, "24 W", 48000),
    ("Acmer P3 48W", "Acmer", 400, 390, "48 W", 48000),
    ("Acmer P3 2W IR", "Acmer", 400, 400, "2 W (infrarosso)", 48000),
    ("Acmer P3 2-in-1 (diodo + IR)", "Acmer", 400, 390, "diodo + 2 W IR", 48000),
    # 0.19.2: richiesto da un utente (rapporto all'assistenza). Dal profilo ufficiale Acmer «ACMER P2.lbdev» (cartella
    # «TF Card Data» del P2, linkata da acmerlaser.com/pages/download, letto il 13/11/2026): area 420 (X) × 400 (Y),
    # 115200 baud, scala S 1000, accelerazione 3000 mm/s², aria assistita comandata con M7 (AIR_ON), niente
    # correzione della scansione. Dalla pagina ufficiale del P2 (SOURCES): versioni da 10, 20 e 33 W, fino a
    # 30.000 mm/min, spot 0,06 × 0,08 mm (10 W) e 0,08 × 0,10 mm (20 e 33 W), area 420 × 800 con il kit di estensione.
    # 0.23.19 (LASER-20261218-2024-1F2A, «dati del produttore»): Acmer P1 S Pro 6W. Pagina ufficiale (SOURCES, letta il
    # 19/12/2026): «6W Laser output», «10000mm/min Engraving speed», «380*370 Large engraving area», «Spot Size: 0.06mm».
    # Nessun dato di una scheda vera: SOLO_ELENCO.
    ("Acmer P1 S Pro 6W", "Acmer", 380, 370, "6 W", 10000),
    ("Acmer P2 10W", "Acmer", 420, 400, "10 W", 30000),
    ("Acmer P2 20W", "Acmer", 420, 400, "20 W", 30000),
    ("Acmer P2 33W", "Acmer", 420, 400, "33 W", 30000),
    # 0.17.18: richiesto da un utente (rapporto FLC-20261109-1514-7E5C). Area 150 × 130 mm, potenza e spot dalle
    # pagine ufficiali Sculpfun (SOURCES, lette il 09/11/2026), che non dicono quale lato è X: qui 130 × 130 per
    # prudenza (AREA_NOTE). La velocità massima non è sulla pagina ufficiale: 10.000 mm/min come nelle schede dei
    # rivenditori; alla connessione vale quella della scheda.
    ("Sculpfun C1 3W", "Sculpfun", 130, 130, "3 W", 10000),
    ("Sculpfun C1 6W", "Sculpfun", 130, 130, "6 W", 10000),
    # 0.18.12: richiesto da un utente (commento sotto un video). È il Ray5 40W uscito nel 2025, una macchina diversa
    # dai Ray5 5/10/20 W: area 385 × 385 mm, 24.000 mm/min, spot 0,10 × 0,15 mm, modulo da 40 W. Dati dall'annuncio
    # ufficiale Longer (SOURCES, letto l'11/11/2026). Alla connessione area e velocità si rileggono dalla scheda.
    ("Longer Ray5 40W", "Longer", 385, 385, "40 W", 24000),
    # 0.18.16: chiesto da Ale. Dalla pagina ufficiale Atomstack (SOURCES, letta l'11/11/2026): versioni da 7 e 12 W,
    # area 300 × 300 mm, spot 0,08 × 0,04 mm. Dal profilo ufficiale del costruttore (pagina «Product Support» di
    # atomstack.com, file Device_SWIFT_V1.02): GRBL su seriale a 460800 baud (BAUD), scala S 1000, niente homing
    # all'avvio. La velocità massima Atomstack non la dichiara: 10.000 è il valore generico, e la nota lo dice.
    ("Atomstack Swift 7W", "Atomstack", 300, 300, "7 W", 10000),
    ("Atomstack Swift 12W", "Atomstack", 300, 300, "12 W", 10000),
    # 0.23.19: chiesto da un utente (LASER-20261218-1239-734A), con le impostazioni lette dalla sua scheda
    # («AAS11A0090-CM-V1.01», Machine: SWIFT_MINI): $130=135, $131=145, $110=$111=10000, $120=$121=1000, $32=1.
    # Pagina ufficiale Atomstack (SOURCES, letta il 18/12/2026): area 135 × 145 mm, diodo da 3,5 W (l'utente scrive 3 W).
    # Nessuna velocità dichiarata dalla pagina: 10000 è quella della scheda.
    ("Atomstack Swift Mini 3,5W", "Atomstack", 135, 145, "3,5 W", 10000),
    # 0.22.9: chiesto da Ale. Atomstack Hurricane (K60), laser CO2 chiuso da 55 W. Dalla pagina ufficiale Atomstack
    # (SOURCES, letta il 25/11/2026): tubo CO2 da 55 W a 10,6 µm, area 500 × 300 mm, fino a 600 mm/s. Dalle istruzioni
    # ufficiali per i programmi laser (pagina «Product Support» di atomstack.com, PDF «Instructions for Using … on
    # AtomStack Hurricane»): cavo USB a 460800 baud (BAUD), origine del piano davanti a sinistra, fuoco a 8 mm.
    # Firmware GRBL (lo dichiara il costruttore). L'homing porta la testa in fondo a
    # sinistra (utenti); il segno delle coordinate dopo l'homing non è documentato: l'angolo non è nel catalogo
    # (CORNER), lo ricava l'homing. Nessun rapporto da una macchina vera: la nota lo dice.
    ("Atomstack Hurricane 55W CO2", "Atomstack", 500, 300, "55 W (CO2)", 36000),
    # 0.18.16: chiesto da Ale («una CNC 3018 con laser al posto del mandrino»). Dati dalla pagina ufficiale SainSmart
    # della Genmitsu 3018-PRO (SOURCES, letta l'11/11/2026): area 300 × 180 mm (Z 45), 1200 mm/min, niente finecorsa;
    # dal manuale ufficiale del kit laser: 5,5 W a 445 nm, fuoco regolabile, $32=1 per il laser. Spot non dichiarato.
    ("Genmitsu CNC 3018-PRO con modulo laser", "SainSmart", 300, 180, "5,5 W", 1200),
    # 0.19.4: chiesto da Ale. Serie E1 (chiusa, CoreXY, telecamera nel coperchio). Dalle pagine ufficiali Sculpfun
    # (SOURCES, lette il 14/11/2026): area 400 × 320 mm, 600 mm/s (= 36.000 mm/min), diodo da 12 W con spot
    # 0,04 × 0,06 mm (E1) o da 21 W con spot 0,06 × 0,08 mm (E1 Pro), modulo infrarosso IR3 da 3 W a 1064 nm con spot
    # 0,03 × 0,03 mm. Le versioni «Dual» sono la stessa macchina con il modulo IR3 nella scatola: i moduli si montano
    # uno alla volta (guida ufficiale «E1 Series User Guide», wiki.sculpfun.com), quindi qui il modulo IR è una voce
    # a sé, come per l'Acmer P3. Dalla tabella delle impostazioni di fabbrica pubblicata da diode-laser-wiki.com
    # (pagina «Sculpfun E1 Enclosed Laser», firmware del 18/06/2026; non è una fonte Sculpfun): $130=400 e $131=320
    # (X è il lato lungo), $110/$111=36000, $120/$121=1000, $30=1000, $32=1, homing acceso ($22=1) verso X− e Y−
    # ($23 con X e Y) con stacco di 1,5 mm, finecorsa veri accesi ($21=1) e limiti software spenti ($20=0).
    # L'angolo dell'homing non è scritto in nessuna delle fonti: resta quello che si indica nella configurazione guidata.
    ("Sculpfun E1 12W", "Sculpfun", 400, 320, "12 W", 36000),
    ("Sculpfun E1 Pro 21W", "Sculpfun", 400, 320, "21 W", 36000),
    ("Sculpfun E1 3W IR", "Sculpfun", 400, 320, "3 W (infrarosso)", 36000),
    # 0.20.1: chiesto da Ale per un tester. Carverall JL9, venduto anche come «X1 Pro». Dalla pagina ufficiale Carverall
    # (SOURCES, letta il 15/11/2026): diodo da 20 W a 455 nm, area 300 × 300 mm, 15.000 mm/min (alcuni annunci dicono
    # 20.000: si usa il valore della pagina ufficiale), scheda GRBL a 32 bit, USB e Wi-Fi, spot non dichiarato. Dal
    # manuale ufficiale «X1Pro_JL9 User Manual_EN» (cartella «User Manual» linkata da carverall.com/pages/carverall-user-
    # guides): chip USB CH340, area 300 × 300 e origine davanti a sinistra nella configurazione GRBL, homing automatico.
    ("Carverall JL9 (X1 Pro) 20W", "Carverall", 300, 300, "20 W", 15000),
    # 0.21.2: chiesta da Ale (foto di un utente). VEVOR A7: modulo «Laser Module A7» fatto da Shenzhen AtomStack, 455 nm,
    # 5–6 W ottici, fuoco fisso; è la Atomstack A5 Pro venduta da VEVOR, quindi stessi valori: area 410 × 400 mm e
    # 10.000 mm/min (schede VEVOR e Best Buy della A7 da 5 W, lette il 21/11/2026), spot 0,08 × 0,08 mm (schede della
    # A7 su Best Buy). Con lo stesso nome «A7» VEVOR vende anche 380 × 400 mm (5 e 10 W) e 400 × 400 mm (10 W):
    # «Leggi dalla macchina» legge quella vera.
    ("VEVOR A7 5W", "VEVOR", 410, 400, "5–6 W", 10000),
    # 0.23.19 (LASER-20261220-1408-4C2C): la A7 da 10 W. Pagina ufficiale vevor.com (SOURCES, letta il 20/12/2026):
    # «Item Model Number A7», 10 W, «40x40cm working area», 10000 mm/min, compatibile con i programmi GRBL via USB.
    # Con lo stesso nome VEVOR vende anche 380 × 400 mm: «Leggi dalla macchina» legge quella vera. SOLO_ELENCO.
    ("VEVOR A7 10W", "VEVOR", 400, 400, "10 W", 10000),
    # 0.21.2: chiesta da un utente (Ale 21/11). Sculpfun iCube Ultra Dual: diodo da 12 W a 455 nm più un modulo
    # infrarosso da 1,2 W a 1064 nm, da cambiare a mano; area 150 × 135 mm (pagina ufficiale Sculpfun EU e manuale), qui
    # 135 × 135 per prudenza perché nessuna fonte dice quale asse è il corto (stessa regola dei C1, vedi AREA_NOTE). Il
    # modulo IR comprato a parte per la iCube Ultra normale porta un finecorsa che riduce l'area allo stesso 150 × 135.
    ("Sculpfun iCube Ultra Dual 12W", "Sculpfun", 135, 135, "12 W", 10000),
    ("Sculpfun iCube Ultra Dual 1.2W IR", "Sculpfun", 135, 135, "1,2 W (infrarosso)", 10000),
    # 0.23.7: chiesta da un utente (Ale 29/11). Sculpfun S30 Ultra: un telaio e una scheda soli, tre teste da 11, 22 e
    # 33 W a 455 nm (pagine ufficiali Sculpfun, SOURCES, lette il 29/11/2026). Area: Sculpfun la vende come 600 × 600 mm
    # e sulle pagine di oggi scrive «the real engraving area is 590x595mm» (con i finecorsa, che sono di serie): qui
    # 590 × 595, e 600 × 600 in AREA_NOTE perché è la corsa che la scheda dichiara di fabbrica ($130/$131 nella tabella
    # di diode-laser-wiki.com, che non è una fonte Sculpfun). Velocità: Sculpfun non ne dichiara una; 6000 mm/min è il
    # limite della scheda ($110/$111) nella stessa tabella e nelle impostazioni di una S30 Ultra vera pubblicate dal
    # proprietario (forum, 11/01/2026), che danno anche $120/$121=1000, $100/$101=80, $30=1000, $32=1, $22=1, $23=7.
    # Dal sorgente del firmware che Sculpfun pubblica per la serie S30 (github.com/Sculpfun-design/S30-Series-Software-
    # Firmware, Grbl_ESP32): 115200 baud, pompa dell'aria sull'uscita del refrigerante (M8/M9), «[OPT:V,15,128]», e la
    # marca scritta solo nei messaggi d'avvio, che di fabbrica sono spenti: per questo il riconoscimento va per area.
    ("Sculpfun S30 Ultra 11W", "Sculpfun", 590, 595, "11 W", 6000),
    ("Sculpfun S30 Ultra 22W", "Sculpfun", 590, 595, "22 W", 6000),
    ("Sculpfun S30 Ultra 33W", "Sculpfun", 590, 595, "33 W", 6000),
    # 0.23.9: chiesta da un utente con il modulo «Chiedi di aggiungere il tuo laser» (LASER-ECAD, 29/11/2026). OMTech
    # K40+, CO2 da 40 W con scheda GRBL (non la M2 Nano delle K40 classiche). Pagina ufficiale OMTech (SOURCES, letta
    # il 30/11/2026): area 200 × 300 mm, 300 mm/s (= 18.000 mm/min). La scheda vera della richiesta risponde
    # [VER:1.1h.24-01-15:], [OPT:VZHL,35,254], $130=300, $131=200 (X è il lato lungo), $110/$111=18000,
    # $120=2000, $121=1500, $30=1000. È la stessa scheda dei rapporti 0A9C e 104A (novembre 2026), che rifiuta G55:
    # per questo sta in NO_G55.
    ("OMTech K40+ 40W CO2", "OMTech", 300, 200, "40 W (CO2)", 18000),
    # 0.23.9: chiesta da un utente (LASER-9085, 29/11/2026, senza contatto). SWIITOL E18 PRO, diodo da 18 W. Nessuna
    # pagina ufficiale SWIITOL trovata il 30/11/2026: niente in SOURCES. Valori dalla scheda vera della richiesta:
    # [VER:V1.055.Oct 13 2023:], [OPT:HLSW,512,2048], $130=365, $131=305, $110=35000, $111=20000 (qui il più basso
    # dei due), $120=4000, $121=1000, $30=1000, 100 passi/mm. L'area 365 × 305 è anche quella delle recensioni.
    ("SWIITOL E18 PRO 18W", "SWIITOL", 365, 305, "18 W", 20000),
    # 0.23.10: chiesta da un utente (LASER-B4B7, 30/11/2026). Ortur R2 Smart, chiusa, con camera; moduli 10 W, 20 W e
    # 1,3 W IR (1064 nm). Pagina ufficiale (SOURCES, letta il 30/11/2026): 300 × 210 mm con il 10 W e l'IR, 300 × 190
    # con il 20 W (come scritto nella richiesta), 20 000 mm/min. Che la scheda parli GRBL lo dicono i negozi
    # («compatibile con i programmi GRBL»), non la pagina ufficiale: lo conferma «Riconosci la macchina».
    ("Ortur R2 Smart 10W / 1.3W IR", "Ortur", 300, 210, "10 W · 1,3 W IR", 20000),
    ("Ortur R2 Smart 20W", "Ortur", 300, 190, "20 W", 20000),
    # 0.23.11: chiesta da un utente (LASER-8E0D, 1/12/2026; scritta «K1 Pro, 10 W», ma la scheda dice K15 Pro e il
    # link è quello della K15 Pro). Pagina ufficiale Carverall (SOURCES, letta il 1/12/2026): diodo da 7 W o 12 W a
    # 455 nm, area 300 × 200 mm (A4), 15 000 mm/min, scheda GRBL a 32 bit, USB e Wi-Fi. La scheda vera della richiesta
    # risponde [VER:1.3a.20211103:], [OPT:PHSW,15,255], [MSG:Using machine:Carverall K15 Pro _C_V02], $130=200 e
    # $131=300 (qui X è il lato corto: si usa la scheda, che è quella che conta per i limiti), $110/$111=7000 (la
    # scheda non va oltre: si usa questo, non i 15 000 della pagina), $120=800, $121=240, $30=1000, 80 passi/mm.
    ("Carverall K15 Pro 7W / 12W", "Carverall", 200, 300, "7 W · 12 W", 7000),
    # 0.23.15: tre richieste arrivate con i rapporti del 9/12/2026.
    # Artilume T1-P (LASER-40DC, 8/12/2026: «7 W, 150 × 200 mm, finecorsa e aria, USB o Wi-Fi»). La scheda vera della
    # richiesta risponde [VER:1.1h.20260408:], [OPT:VPH,63,512], [MSG:Using machine:SC T1 P], $130=150, $131=200,
    # $110/$111=10000, $120/$121=200, $30=1000, 80 passi/mm, homing e limiti accesi ($22=1, $20=1, $27=2). Il sito del
    # produttore (SOURCES, letto il 9/12/2026) dà area 6 × 8 pollici e 10 000 mm/min e non scrive la potenza: i 7 W
    # sono quelli della richiesta (i negozi la vendono anche da 3 W), e la nota lo dice.
    ("Artilume T1-P 7W", "Artilume", 150, 200, "7 W", 10000),
    # Enjoywood CEL-E10 Pro. Pagina ufficiale (SOURCES, letta il 9/12/2026): «Real 10W Output Power», area
    # 410 × 400 mm, 11 000 mm/min, punto 0,06 mm, USB; programmi indicati: quelli per schede GRBL. Il produttore non
    # dice quale lato è X: come per gli altri si usa il più piccolo per tutti e due (AREA_NOTE).
    ("Enjoywood CEL-E10 Pro 10W", "Enjoywood", 400, 400, "10 W", 11000),
    # Creality Falcon2 12W. Negozio ufficiale Creality (SOURCES, letto il 9/12/2026): modulo da 12 W, punto
    # 0,06 × 0,08 mm, 25 000 mm/min, aria integrata; l'area 400 × 415 mm è quella della serie Falcon2 (domande
    # frequenti ufficiali, wiki.creality.com/en/laser-engraver/falcon2/FAQ).
    ("Creality Falcon2 12W", "Creality", 400, 415, "12 W", 25000),
    # 0.23.15, richieste del 9/12/2026 pomeriggio (LASER-63A6 e LASER-1A18).
    # AlgoLaser DIY KIT MK3: pagina ufficiale (SOURCES, letta il 9/12/2026): area 400 × 400 mm, 15 000 mm/min, moduli
    # da 8, 15 e 20 W; la richiesta è per quello da 15 W («limit switches yes»). Il punto del laser la pagina non lo
    # scrive: resta quello comune. Messa dopo le altre AlgoLaser: una scheda AlgoLaser 400 × 400 resta, come prima,
    # proposta per prima come Alpha 22W.
    ("AlgoLaser DIY KIT MK3 15W", "AlgoLaser", 400, 400, "15 W", 15000),
    # Artilume U1: pagina ufficiale (SOURCES, letta il 9/12/2026): area «200 × 150 mm», «up to 7,000 mm/min», moduli
    # da 3, 7 e 12 W, USB e Wi-Fi. La richiesta non dava dati usabili (area «10 × 10 mm»): i valori sono solo quelli
    # del produttore, che non dice quale lato è X; collegata, la scheda dà i suoi ($130/$131).
    ("Artilume U1", "Artilume", 200, 150, "3–12 W", 7000),
    # 0.23.15, richiesta del 9/12/2026 sera (LASER-9C24). Acmer K1: pagina ufficiale (SOURCES, letta il 10/12/2026):
    # macchina chiusa, area 150 × 150 mm, 10 000 mm/min, moduli da 2,5, 3,5, 7 e 12 W. La pagina non dice scheda,
    # firmware né come si comanda l'aspiratore dei fumi (chiesto nella richiesta): nessun comando inventato.
    ("Acmer K1 (2,5W / 3,5W / 7W / 12W)", "Acmer", 150, 150, "2,5–12 W", 10000),
    # 0.23.16, richieste del 10–11/12/2026. Tutte dalla sola pagina del produttore (SOURCES, lette l'11/12/2026),
    # senza i dati di una scheda vera: si scelgono dall'elenco (SOLO_ELENCO); collegata, vale quello che dice la scheda.
    # TOOCAA L2 (LASER-20261210-0503-F8C2): scheda tecnica ufficiale: area 400 × 395 mm per i moduli da 10 e 20 W,
    # 400 mm/s, punto 0,08 × 0,18 (10 W) e 0,15 × 0,27 mm (20 W), USB-C e scheda TF, programmi per schede GRBL. Il
    # produttore non dice quale lato è X: come per gli altri si usa il più piccolo per tutti e due (AREA_NOTE).
    ("TOOCAA L2 10W", "TOOCAA", 395, 395, "10 W", 24000),
    ("TOOCAA L2 20W", "TOOCAA", 395, 395, "20 W", 24000),
    # Longer Ray5 miniS (LASER-20261211-0002-51BB): pagina ufficiale: «X*Y=130*120mm» per i moduli da 5,5 e 10 W
    # (130 × 140 quelli da 2,5 e 3,5 W, che sono la «Longer Ray5 Mini» di prima), 12 000 mm/min, punto 0,06 × 0,06 mm
    # (10 W) e 0,08 × 0,08 mm (5,5 W), scheda a 32 bit.
    ("Longer Ray5 MiniS 10W", "Longer", 130, 120, "10 W", 12000),
    ("Longer Ray5 MiniS 5,5W", "Longer", 130, 120, "5,5 W", 12000),
    # Laservii M1s (LASER-20261211-0003-5DDD, che dava «30 × 30 mm»): pagina ufficiale: 305 × 205 mm con il modulo da
    # 12 W, 285 × 205 mm con quello da 24 W, 36 000 mm/min, punto 0,05 × 0,08 (12 W) e 0,08 × 0,10 mm (24 W); firmware
    # GRBL su scheda MKS ESP32 a struttura CoreXY.
    ("Laservii M1s 12W", "Laservii", 305, 205, "12 W", 36000),
    ("Laservii M1s 24W", "Laservii", 285, 205, "24 W", 36000),
    # 0.23.17, richieste dell'11/12/2026. Dalle sole fonti del produttore (SOURCES, lette il 12/12/2026), senza i dati
    # di una scheda vera: si scelgono dall'elenco (SOLO_ELENCO); collegata, vale quello che dice la scheda.
    # Elegoo Phecda (LASER-20261211-1550-0067): manuale ufficiale «basic operation manual, v2» e pagina del prodotto:
    # area 400 × 400 mm, moduli da 10 e 20 W, punto 0,06 × 0,06 mm (10 W) e 0,07 × 0,13 mm (20 W), velocità massima
    # 25 000 mm/min sulla X e 18 000 sulla Y: si tiene la più bassa, che vale per tutti e due gli assi. Fuoco a mano
    # (35 e 40 mm). Finecorsa non di serie (accessorio): l'homing lo dice la scheda ($22). Firmware non dichiarato.
    ("Elegoo Phecda 10W", "Elegoo", 400, 400, "10 W", 18000),
    ("Elegoo Phecda 20W", "Elegoo", 400, 400, "20 W", 18000),
    # AlgoLaser DIY KIT (LASER-20261211-2040-81D6, che dava 5 W e 400 × 430): pagina ufficiale di confronto 5 W / 10 W:
    # area 400 × 400 mm, 12 000 mm/min, punto 0,04 × 0,09 (5 W) e 0,05 × 0,10 mm (10 W). È la serie prima della MK3.
    ("AlgoLaser DIY KIT 5W", "AlgoLaser", 400, 400, "5 W", 12000),
    ("AlgoLaser DIY KIT 10W", "AlgoLaser", 400, 400, "10 W", 12000),
    # BlazeX M3 (LASER-20261211-2233-7C83): manuale ufficiale «M3 User Manual» V01-20260806 (Product Parameters) e
    # pagina del prodotto blazexlaser.com, letti il 12/12/2026: area «150x200mm», moduli a 455 nm da 3, 5 e 10 W (più
    # un infrarosso da 1 W a parte), fino a 20 000 mm/min, USB con chip CH341 e Wi-Fi, programmi per schede GRBL.
    # Il manuale non dice quale lato è X: come per gli altri si usa il più piccolo per tutti e due (AREA_NOTE); collegata,
    # l'area la dice la scheda. Punto del laser non dichiarato. La M3 Pro (36 000 mm/min) è un'altra macchina.
    ("BlazeX M3", "BlazeX", 150, 150, "3–10 W", 20000),
    # 0.23.18, richiesta del 14/12/2026 (LASER-20261214-1507-6AB0, «LUNYEE LEE LE-4040, 10 W», senza area). Pagina
    # ufficiale del produttore (SOURCES, letta il 17/12/2026), tabella delle caratteristiche: «LUNYEE 4040 Laser
    # Engraver», area 400 × 400 mm, moduli da 5,5 e 10 W, punto 0,07 × 0,07 mm (la descrizione dice 0,06: si tiene la
    # tabella), 10 000 mm/min, scheda a 32 bit con «GRBL 1.1f», finecorsa. La «4040 Pro» (CoreXY, 30 000 mm/min) è
    # un'altra macchina e non c'è. Solo elenco: della scheda vera non si sa ancora che cosa scrive.
    ("LUNYEE 4040 (5,5W / 10W)", "LUNYEE", 400, 400, "5,5–10 W", 10000),
    # 0.25.0 (rapporto 625F). Acmer S2 Pro: pagina ufficiale (SOURCES, letta il 24/12/2026): moduli da 36 e 48 W, area
    # 400 × 400 mm, 24 000 mm/min, punto 0,08 × 0,10 mm, pompa dell'aria di serie. Scheda vera del rapporto (MKS DLC32,
    # 1.1h.20251114, $130=$131=400): non dice la potenza e saluta con «SimpleLaser 1.1h»; si sceglie dall'elenco.
    ("Acmer S2 Pro 36W", "Acmer", 400, 400, "36 W", 24000),
    ("Acmer S2 Pro 48W", "Acmer", 400, 400, "48 W", 24000),
    # 0.25.0 (LASER-20261223-1225-D776). AlgoLaser Pixi: pagine ufficiali (SOURCES, lette il 24/12/2026): macchina
    # chiusa, area 100 × 100 mm, moduli da 3, 5 e 10 W, 6000 mm/min. Nessun dato di una scheda vera.
    ("AlgoLaser Pixi (3W / 5W / 10W)", "AlgoLaser", 100, 100, "3–10 W", 6000),
    # 0.25.1, richieste del 24–27/12/2026. Dalle fonti del produttore (SOURCES, lette il 28/12/2026), senza i dati di una
    # scheda vera: si scelgono dall'elenco (SOLO_ELENCO); collegata, vale quello che dice la scheda.
    # Sculpfun S6 Pro (6E89, F70E): manuale Sculpfun «S6/S6 Pro»: area 410 × 420 mm, circa 5,5 W, punto quadrato da
    # 0,08 mm, GRBL a 115200 con chip CH340, nessun finecorsa. La velocità massima non la dichiara: 6000 per prudenza.
    ("Sculpfun S6 Pro", "Sculpfun", 410, 420, "5,5 W", 6000),
    # NEJE Max 4 con il modulo E80 (7927, 6B55): pagina ufficiale: titolo «720×450mm» (un'immagine dice 700 × 460, i
    # negozi 750 × 460: si tiene il titolo), 24 W, punto 0,09 mm, «1000mm/s High-Speed Stability» = 60 000 mm/min. Il
    # lato lungo è la X (telaio 970 × 582 mm). Asse Z motorizzato: lo dice la persona, qui non si accende niente.
    ("NEJE Max 4 E80 24W", "NEJE", 720, 450, "24 W", 60000),
    # Artilume T1 (FD03): sito ufficiale: 6 × 8 pollici, 10 000 mm/min, moduli da 3, 7 e 12 W. È il telaio della T1-P
    # senza rialzo e coperchio; quale lato è X non lo dice (AREA_NOTE).
    ("Artilume T1 (3W / 7W / 12W)", "Artilume", 150, 150, "3–12 W", 10000),
    # Laser Tree K1 Mini Plus (84D9): pagina ufficiale: 20 W, 400 × 800 mm, 10 000 mm/min. Quale lato è X non lo dice.
    ("Laser Tree K1 Mini Plus 20W", "Laser Tree", 400, 400, "20 W", 10000),
)
# area dichiarata dal produttore, quando è stata ridotta per prudenza (vedi sopra)
# 0.23.15: modelli messi nel catalogo dalla sola pagina del produttore, senza aver mai visto che cosa scrive la loro
# scheda. Si scelgono dall'elenco; nel riconoscimento automatico per area non tolgono il posto a un modello della
# stessa marca e con la stessa area che c'era già (una AlgoLaser 400 × 400 resta «Alpha 22W», la scheda «SC T1 P»
# resta «Artilume T1-P 7W»: la U1 ha la stessa area con i lati scambiati). Quando arriva un rapporto con i dati di
# una scheda vera, la voce esce da qui.
SOLO_ELENCO = frozenset({"AlgoLaser DIY KIT MK3 15W", "Artilume U1", "Acmer K1 (2,5W / 3,5W / 7W / 12W)",
                         # 0.23.16
                         "TOOCAA L2 10W", "TOOCAA L2 20W", "Longer Ray5 MiniS 10W", "Longer Ray5 MiniS 5,5W",
                         "Laservii M1s 12W", "Laservii M1s 24W",
                         # 0.23.17
                         "Elegoo Phecda 10W", "Elegoo Phecda 20W", "AlgoLaser DIY KIT 5W", "AlgoLaser DIY KIT 10W",
                         "BlazeX M3", "iKier K1 Pro Max 48W", "Atomstack A12 Pro 12W",
                         # 0.23.18
                         "LUNYEE 4040 (5,5W / 10W)",
                         # 0.23.19
                         "iKier K1 Pro 24W", "Acmer P1 S Pro 6W", "Two Trees TS2 20W", "VEVOR A7 10W",
                         # 0.25.0
                         "Acmer S2 Pro 36W", "Acmer S2 Pro 48W", "AlgoLaser Pixi (3W / 5W / 10W)",
                         # 0.25.1
                         "Sculpfun S6 Pro", "NEJE Max 4 E80 24W", "Artilume T1 (3W / 7W / 12W)",
                         "Laser Tree K1 Mini Plus 20W"})

AREA_NOTE = {
    "Mecpow X3 5W": (410, 400), "Mecpow X3 Pro 10W": (410, 400), "Mecpow X4 22W / X4 Pro 22W": (410, 400),
    "Mecpow X4 Pro 40W": (400, 398), "Longer Ray5 Mini": (130, 140), "Creality CR-Laser Falcon 5W": (400, 415),
    "Atomstack A70 Max": (850, 800), "Longer Ray5 20W": (400, 365), "Enjoywood CEL-E10 Pro 10W": (410, 400),
    "Sculpfun C1 3W": (150, 130), "Sculpfun C1 6W": (150, 130),
    "TOOCAA L2 10W": (400, 395), "TOOCAA L2 20W": (400, 395),  # 0.23.16
    "BlazeX M3": (150, 200),  # 0.23.17
    "Artilume T1 (3W / 7W / 12W)": (150, 200), "Laser Tree K1 Mini Plus 20W": (400, 800),  # 0.25.1
    "Sculpfun iCube Ultra Dual 12W": (150, 135), "Sculpfun iCube Ultra Dual 1.2W IR": (150, 135),
    "Sculpfun S30 Ultra 11W": (600, 600), "Sculpfun S30 Ultra 22W": (600, 600), "Sculpfun S30 Ultra 33W": (600, 600),
}
# pagine ufficiali da cui vengono i valori dei modelli aggiunti nella 0.12.0
SOURCES = {
    # 0.25.1
    "Sculpfun S6 Pro": "https://manuals.plus/m/8a349c24381682e4c4d264f605e93e447760f778e8c61d7a55063c6af20e7cae_optim.pdf",
    "NEJE Max 4 E80 24W": ("https://neje.shop/products/neje-max-4-e80-laser-engraver-performance-monster-designed-for-"
                           "fast-cutting-and-engraving-for-large-projects"),
    "Artilume T1 (3W / 7W / 12W)": "https://artilumelab.com/products/artilume-t1-foldable-laser-engraver",
    "Laser Tree K1 Mini Plus 20W": "https://lasertree.com/products/laser-tree-k1-mini-plus-20w-laser-cutting-engraving-machine",
    # 0.25.0
    "Acmer S2 Pro 36W": "https://acmerlaser.com/products/acmer-s2-pro-laser-engraver",
    "Acmer S2 Pro 48W": "https://acmerlaser.com/products/acmer-s2-pro-laser-engraver",
    "AlgoLaser Pixi (3W / 5W / 10W)": "https://www.algolaser.com/products/algolaser-pixi-smart-laser-rotary-set",
    # 0.23.17
    "iKier K1 Pro Max 48W": "https://www.ikier.com/products/ikier-k1-pro-max-48w",
    "iKier K1 Pro 24W": "https://www.ikier.com/products/ikier-k1-pro-24w",  # 0.23.19
    "Acmer P1 S Pro 6W": "https://acmerlaser.com/products/acmer-p1-s-pro-6w-laser-engraving-machine",  # 0.23.19
    "Two Trees TS2 20W": "https://uk.twotrees3d.com/products/twotrees-ts2-20w-laser-engraver",  # 0.23.19
    "Creality Falcon A1C (5W / 10W)": "https://wiki.creality.com/en/laser-engraver/falcon-a1c/a1c-faq",  # 0.23.19
    "VEVOR A7 10W": ("https://vevor.com/laser-engraving-machine-c_11141/vevor-laser-engraver-10w-output-laser-engraving-"
                     "machine-15-7-x-15-7-large-working-area-10000mm-min-movement-speed-compressed-spot-with-rotary-"
                     "roller-laser-cutter-for-wood-metal-acrylic-p_010188542563"),  # 0.23.19
    "Atomstack A12 Pro 12W": "https://atomstack.com/products/atomstack-x12-pro",
    # 0.23.16
    "TOOCAA L2 10W": "https://www.toocaa.com/blogs/user-guide/toocaa-l2-specification",
    "TOOCAA L2 20W": "https://www.toocaa.com/blogs/user-guide/toocaa-l2-specification",
    "Longer Ray5 MiniS 10W": "https://www.longer.net/products/longer-ray5-minis-laser-engraver",
    "Longer Ray5 MiniS 5,5W": "https://www.longer.net/products/longer-ray5-minis-laser-engraver",
    "Laservii M1s 12W": "https://laservii.com/products/m1s-enclosed-laser-engraver",
    "Laservii M1s 24W": "https://laservii.com/products/m1s-enclosed-laser-engraver",
    # 0.23.17
    "Elegoo Phecda 10W": "https://www.elegoo.com/products/elegoo-phecda-laser-engraver-cutter-10w-20w",
    "Elegoo Phecda 20W": "https://www.elegoo.com/products/elegoo-phecda-laser-engraver-cutter-10w-20w",
    "AlgoLaser DIY KIT 5W": "https://algolaser.com/pages/comparison-of-diykit-10w-and-diykit-5w-parameters",
    "AlgoLaser DIY KIT 10W": "https://algolaser.com/pages/comparison-of-diykit-10w-and-diykit-5w-parameters",
    "BlazeX M3": "https://blazexlaser.com/products/blazex-m3-laser-engraving-machine",
    "LUNYEE 4040 (5,5W / 10W)": "https://www.lunyeecnc.com/products/lunyee-4040-laser-engraving-machine",  # 0.23.18
    # 0.23.15
    "Artilume T1-P 7W": "https://artilumelab.com/products/t1-foldable-laser-engraver-with-app-control-riser-protective-casing-portable-engraving-machine-for-beginners",
    "Enjoywood CEL-E10 Pro 10W": "https://enjoywoodtool.com/products/10w-laser-engraving-machine",
    "Creality Falcon2 12W": "https://store.creality.com/au/products/creality-falcon2-12w",
    "AlgoLaser DIY KIT MK3 15W": "https://algolaser.com/products/algolaser-diy-kit-mk3-diode-laser-engraver",
    "Artilume U1": "https://artilumelab.com/products/artilume-u1-laser-engraver-cutter",
    "Acmer K1 (2,5W / 3,5W / 7W / 12W)": "https://acmerlaser.com/products/acmer-k1-enclosed-portable-laser-engraver",
    "Acmer P2 10W": "https://acmerlaser.com/products/acmer-p2-laser-engraver-cutter-machine",
    "Acmer P2 20W": "https://acmerlaser.com/products/acmer-p2-laser-engraver-cutter-machine",
    "Acmer P2 33W": "https://acmerlaser.com/products/acmer-p2-laser-engraver-cutter-machine",
    "Acmer P3 24W": "https://acmerlaser.com/pages/download",
    "Acmer P3 48W": "https://acmerlaser.com/products/acmer-p3-48w-diode-enclosed-laser-engraver",
    "Acmer P3 2W IR": "https://acmerlaser.com/pages/download",
    "Acmer P3 2-in-1 (diodo + IR)": "https://acmerlaser.com/products/acmer-p3-ir-diode-laser-engraver",
    "Mecpow X3 5W": "https://mecpow.com/products/mecpow-x3-5w-laser-engraver",
    "Mecpow X3 Pro 10W": "https://mecpow.com/products/mecpow-x3-pro-10w-laser-engraver",
    "Mecpow X4 22W / X4 Pro 22W": "https://mecpow.com/products/x4-22w-powerful-laser-engraver",
    "Mecpow X4 Pro 40W": "https://mecpow.com/products/mecpow-x4-pro-40w-laser-engraving-machine",
    "Mecpow X5 Pro 33W": "https://mecpow.com/products/x5-pro-33w-laser-engraving-machine-with-air-pump",
    "Mecpow X3S 7W": "https://mecpow.com/products/mecpow-x3s-7w-laser-engraver",
    "Mecpow X3S 12W": "https://mecpow.com/products/mecpow-x3s-12w-laser-engraver",
    "Longer Ray5 Mini": "https://www.longer.net/products/longer-ray5-mini-laser-engraver",
    "Creality CR-Laser Falcon 5W": "https://www.crealityfalcon.com/products/cr-laser-falcon-5w-laser-engraver",
    "Atomstack A70 Max": "https://atomstack.com/products/atomstack-a70-max",
    "Atomstack X30 Pro / S30 Pro / A30 Pro": "https://atomstack.com/products/refurbished-atomstack-x30-pro-laser-engraver",
    "Ortur R2 Smart 10W / 1.3W IR": "https://ortur.net/products/ortur-r2-smart-laser-engraver",
    "Ortur R2 Smart 20W": "https://ortur.net/products/ortur-r2-smart-laser-engraver",
    "Ortur Aufero Laser 1 (AL1)": "https://ortur.net/pages/support-al1",
    "Ortur Aufero Laser 2 (AL2)": "https://ortur.net/pages/support-al2",
    "Sculpfun SF-A9 40W": "https://www.sculpfun.com/products/sculpfun-sf-a9-40w-laser-engraver-cutting-machine",
    "Sculpfun iCube Pro Max 10W": "https://sculpfun.com/products/sculpfun-icube-portable-laser-engraving-machine",
    "Sculpfun iCube Ultra 12W": "https://eu.sculpfun.com/products/icube-ultra-portable-laser-engraving-machine",
    # 0.21.2: la pagina EU è la stessa per la versione normale e per la Dual (tabella «Specification» con le due colonne)
    "Sculpfun iCube Ultra Dual 12W": "https://eu.sculpfun.com/products/icube-ultra-portable-laser-engraving-machine",
    "Sculpfun iCube Ultra Dual 1.2W IR": "https://eu.sculpfun.com/products/icube-ultra-portable-laser-engraving-machine",
    # 0.21.2: scheda della A7 da 5 W, 16,1 × 15,7 pollici (410 × 400 mm), 10.000 mm/min (Best Buy, venditore VEVOR)
    "VEVOR A7 5W": "https://www.bestbuy.com/product/vevor-laser-engraver-5w-output-laser-engraving-machine-16-1-x-15-7-"
                   "large-working-area-10000mm-min-movement-speed-blue/JJGHK4KR8V",
    "Sculpfun C1 3W": "https://www.sculpfun.com/products/sculpfun-c1-mini-laser-engraver-3w",
    "Sculpfun C1 6W": "https://eu.sculpfun.com/products/sculpfun-c1-6w-mini-portable-laser-engraver",
    "Atomstack A5 Pro": "https://atomstack.com/products/refurbished-atomstack-a5-m50-pro-laser-engraver",
    "Creality Falcon A1 10W": "https://www.crealityfalcon.com/products/falcon-a1-10w-enclosed-laser-engraver-and-cutter",
    "Creality Falcon A1 Pro 20W": "https://www.crealityfalcon.com/products/falcon-a1-pro-20w-dual-laser-engraver",
    "Creality Falcon2 Pro 22W / 40W": "https://crealityfalcon.com/products/falcon2-pro-60w-enclosed-laser-cutter-and-engraver",
    "Creality Falcon2 Pro 60W": "https://crealityfalcon.com/products/falcon2-pro-60w-enclosed-laser-cutter-and-engraver",
    "Two Trees TTS-10 Pro": "https://uk.twotrees3d.com/collections/tts-series/products/tts-10-pro-diode-laser-engraver-twotrees",
    "Two Trees TTS-20 Pro": "https://uk.twotrees3d.com/collections/tts-series/products/tts-20-20w-laser-engraver-machine",
    "AlgoLaser Alpha 22W": "https://algolaser.com/pages/comparison-of-alpha-and-delta-parameters",
    "AlgoLaser Alpha MK2 20W": "https://algolaser.com/products/alpha-mk2-20w-smart-enclosed-diode-laser-engraver",
    "AlgoLaser Alpha MK2 40W": "https://algolaser.com/products/alpha-mk2-20w-smart-enclosed-diode-laser-engraver",
    "AlgoLaser Delta 22W": "https://algolaser.com/products/algolaser-delta-22w-diode-laser-engraver",
    "Genmitsu Jinsoku LC-40": "https://www.sainsmart.com/products/jinsoku-lc40-laser-engraver-wireless-control-candle-support",
    "Genmitsu L8 20W": "https://www.sainsmart.com/products/l8-laser-engraver",
    "Genmitsu L8 40W": "https://www.sainsmart.com/products/l8-laser-engraver",
    "Genmitsu LE5040": "https://www.sainsmart.com/products/genmitsu-le5040-cnc-laser-engraver-machine",
    "Genmitsu Kortek 2,5W / 5W / 10W": "https://sainsmart.com/products/kortek-laser",  # 0.23.18
    "Longer Ray5 5W": "https://longer3d.com/products/longer-ray5-laser-engraver",
    "Longer Ray5 10W": "https://www.longer3d.com/products/longer-ray5-10w-laser-engraver",
    "Longer Ray5 20W": "https://www.longer.net/products/longer-ray5-laser-engraver-5w-10w-20w",
    "Longer Ray5 40W": "https://www.longer3d.com/blogs/news/"
                       "the-all-new-ray5-40w-ultra-fine-laser-engraver-smarter-control-full-upgrade",
    "Atomstack Swift 7W": "https://atomstack.com/products/atomstack-swift-laser-engraver",
    "Atomstack Swift 12W": "https://atomstack.com/products/atomstack-swift-laser-engraver",
    "Atomstack Swift Mini 3,5W": "https://atomstack.com/en-eu/products/atomstack-swift-mini-laser-engraver",
    "Atomstack Hurricane 55W CO2": "https://atomstack.com/products/atomstack-hurricane",
    "Genmitsu CNC 3018-PRO con modulo laser": "https://www.sainsmart.com/products/sainsmart-genmitsu-cnc-router-3018-pro-diy-kit",
    "Sculpfun E1 12W": "https://www.sculpfun.com/products/sculpfun-e1-enclosed-dual-laser-engraving-machine",
    "Sculpfun S30 Ultra 11W": "https://www.sculpfun.com/products/sculpfun-s30-ultra-11w-laser-engraving-machine",
    "Sculpfun S30 Ultra 22W": "https://eu.sculpfun.com/products/sculpfun-s30-ultra-22w-laser-engraving-machine",
    "Sculpfun S30 Ultra 33W": "https://www.sculpfun.com/products/sculpfun-s30-ultra-33w-laser-engraving-machine",
    "Sculpfun E1 Pro 21W": "https://www.sculpfun.com/products/sculpfun-e1-pro-enclosed-laser-engraving-machine",
    "Sculpfun E1 3W IR": "https://www.sculpfun.com/products/sculpfun-ir3-3w-infrared-laser-module-for-e1-enclosed-laser-engraver",
    "Carverall JL9 (X1 Pro) 20W": "https://www.carverall.com/products/x1pro-laser-engraver",
    "OMTech K40+ 40W CO2": "https://omtech.com/products/40w-usb-032r-us",  # 0.23.9
    "Carverall K15 Pro 7W / 12W": "https://www.carverall.com/products/k15-pro-laser-engraver",  # 0.23.11
    "Atomstack Maker A10 V2": "https://atomstack.com/it/pages/firmware-and-manual-download-1",  # 0.23.11
    "Atomstack Maker A5 V2": "https://atomstack.com/it/pages/firmware-and-manual-download-1",  # 0.23.11
}
# firmware che rispondono error:20 a G55 (visto nel registro di un Acmer S1, firmware 1.0.4 del 2025)
NO_G55 = {"Acmer S1 (2,5W / 3,5W / 6W)", "OMTech K40+ 40W CO2"}  # 0.23.9: OMTech K40+ (rapporti 0A9C, 104A, ECAD)
# note da mostrare quando si sceglie il modello
NOTES = {
    "Genmitsu Jinsoku LC-40": tr("Il LC-40 esce dalla fabbrica con il firmware per l'app: per usarlo con FreeLaserCut "
                                 "va caricato il firmware GRBL che SainSmart mette a disposizione."),
    "AlgoLaser Delta 22W": tr("Il Delta si può collegare anche via Wi-Fi (pulsante Wi-Fi accanto alla porta): "
                              "l'indirizzo si legge nell'app AlgoLaser."),
    "Sculpfun iCube Pro Max 10W": tr("Gli iCube si collegano con il cavo USB (il Bluetooth serve solo per l'app)."),
    "Scheda Makerbase MKS DLC32": tr(
        "MKS DLC32: collega la macchina e premi «Leggi dalla macchina» per l'area di lavoro vera. Se premendo una "
        "freccia la testa va dalla parte opposta, spunta «Inverti l'asse X/Y» nel pannello Laser. Via Wi-Fi la porta "
        "è di solito 8080. Se il firmware non accetta G55, FreeLaserCut se ne accorge alla prima verifica. L'aria "
        "assistita parte con M7: se la tua pompa non parte, prova M8 in Macchina → Air assist."),
    "Sculpfun iCube Ultra 12W": tr("Gli iCube si collegano con il cavo USB (il Bluetooth serve solo per l'app)."),
}
for _n in ("Acmer P3 24W", "Acmer P3 48W", "Acmer P3 2W IR", "Acmer P3 2-in-1 (diodo + IR)"):
    NOTES[_n] = tr("Acmer P3: struttura CoreXY, si collega con il cavo USB (il Wi-Fi serve all'app). Correzione della "
                   "scansione avanti e indietro già impostata con i valori di Acmer. Il P3 da 48W e il 2-in-1 hanno "
                   "un'area di 400 × 390 mm, il 24W e il 2W IR di 400 × 400. Collegando la macchina, l'area vera si "
                   "legge dalla scheda.")
_P2 = ("Acmer P2 10W", "Acmer P2 20W", "Acmer P2 33W")
for _n in _P2:
    NOTES[_n] = tr("Acmer P2: area 420 × 400 mm e aria assistita comandata con M7 (dal profilo ufficiale Acmer), già "
                   "impostate scegliendo questo modello. Con il kit di estensione l'area diventa 420 × 800 mm: collega "
                   "la macchina e premi «Leggi dalla macchina», l'area vera si legge dalla scheda.")
NOTES["Creality Falcon A1 10W"] = tr(
    "La telecamera del Falcon A1 è nel coperchio e passa dallo stesso cavo USB: nel pannello Camera si chiama di "
    "solito «Creality Falcon Camera». Usala con il coperchio chiuso bene (socchiuso cambia l'inquadratura) e con la "
    "luce accesa. Se l'immagine è nera premi ⟳ nel pannello Camera.")
NOTES["Creality Falcon A1 Pro 20W"] = tr(
    "Falcon A1 Pro: stessa famiglia del Falcon A1, area 358 × 268 mm. Collegando la macchina, «Leggi dalla macchina» "
    "legge l'area vera dalla scheda. Il modulo a infrarosso da 2 W non è ancora stato provato con FreeLaserCut.")
NOTES["iKier X5 Pro 5W"] = tr(
    "Area e punto del laser vengono dal manuale del produttore, che non dichiara la velocità massima: 10.000 mm/min è "
    "un valore di partenza prudente. Collegando la macchina, «Leggi dalla macchina» legge area e velocità vere dalla "
    "scheda.")
NOTES["ATEZR P20 Plus 20W"] = tr(
    "Area e punto del laser vengono dal comunicato del produttore; la velocità (24.500 mm/min) è quella letta sulla "
    "scheda di una macchina vera. Collegando la macchina, «Leggi dalla macchina» legge area e velocità vere dalla "
    "scheda.")
NOTES["iKier K1 Pro Max 48W"] = tr(
    "Valori letti sulla scheda di una macchina vera e pagina del produttore. La scheda non dice la marca: sceglila "
    "dall'elenco. Collegando la macchina, «Leggi dalla macchina» legge area e velocità vere dalla scheda.")
NOTES["Atomstack A12 Pro 12W"] = tr(
    "Dati del produttore (venduta anche come X12 Pro): non è ancora stata provata con FreeLaserCut. Collegando la "
    "macchina, «Leggi dalla macchina» legge area e velocità vere dalla scheda.")
NOTES["Mecpow X5 22W"] = tr(
    "Area, velocità e punto del laser vengono dalla scheda di un rivenditore: la pagina ufficiale Mecpow oggi descrive "
    "solo l'X5 Pro 33W. Collegando la macchina, «Leggi dalla macchina» legge area e velocità vere dalla scheda.")
for _n in ("Mecpow X3S 7W", "Mecpow X3S 12W"):
    NOTES[_n] = tr("Con il kit di estensione dell'asse Y (venduto a parte) l'area diventa 360 × 730 mm: collegando la "
                   "macchina e premendo «Leggi dalla macchina», l'area vera si legge dalla scheda.")
NOTES["Genmitsu CNC 3018-PRO con modulo laser"] = tr(
    "CNC 3018 con il modulo laser al posto del mandrino; vale come partenza anche per le altre CNC 3018 con "
    "scheda GRBL. Per il laser la scheda deve avere la modalità laser accesa ($32=1; rimettila a 0 quando "
    "rimonti il mandrino). Non ha finecorsa: l'origine è dove si trova la testa all'accensione, e il fuoco si "
    "regola a mano. Attenzione: accendendo la macchina o collegando il cavo USB il laser può accendersi per un "
    "attimo (lo dice il manuale SainSmart): occhiali e niente di infiammabile sotto. Collegando la macchina e "
    "premendo «Leggi dalla macchina», area e velocità vere si leggono dalla scheda.")
for _n in ("Atomstack Swift 7W", "Atomstack Swift 12W"):
    NOTES[_n] = tr("Atomstack Swift: si collega con il cavo USB a 460800 baud (dal profilo ufficiale Atomstack), già "
                   "impostati scegliendo questo modello. Atomstack non dichiara la velocità massima: qui c'è il valore "
                   "generico di 10.000 mm/min. Collegando la macchina e premendo «Leggi dalla macchina», velocità e area "
                   "vere si leggono dalla scheda (anche con il kit di estensione dell'area).")
# 0.22.9: Atomstack Hurricane (CO2). Valori dalle fonti ufficiali, nessuna macchina vera provata
NOTES["Atomstack Hurricane 55W CO2"] = tr(
    "Atomstack Hurricane (CO2 da 55 W): si collega con il cavo USB a 460800 baud (dalle istruzioni ufficiali "
    "Atomstack), già impostati scegliendo questo modello. Area 500 × 300 mm, homing in fondo a sinistra, fuoco a "
    "8 mm. Il raggio di un laser CO2 non si vede: qui il Puntino non serve da puntatore, tienilo spento. I valori "
    "vengono dalle fonti ufficiali e non sono ancora stati provati su una macchina vera: con il laser collegato usa "
    "«Leggi dalla macchina» e fai la prova delle frecce prima di incidere.")
NOTES["VEVOR A7 5W"] = tr(
    "VEVOR A7 da 5 W: è la stessa macchina dell'Atomstack A5 Pro (il modulo è fatto da AtomStack), con area 410 × 400 "
    "mm e 10.000 mm/min. Con il nome A7 VEVOR vende anche versioni da 380 × 400 e, da 10 W, 400 × 400 mm: collegando "
    "la macchina, «Leggi dalla macchina» legge l'area vera. Prima di lavorare controlla che il pulsante d'emergenza "
    "davanti sia sbloccato.")
NOTES["Sculpfun iCube Ultra 12W"] = NOTES["Sculpfun iCube Ultra 12W"] + " " + tr(
    "Hai la Dual o hai montato il modulo infrarosso? Scegli le voci «iCube Ultra Dual».")
# 0.21.2: la iCube Ultra Dual. Le due voci sono la stessa macchina con un modulo diverso montato.
ICUBE_DUAL = ("Sculpfun iCube Ultra Dual 12W", "Sculpfun iCube Ultra Dual 1.2W IR")
for _n in ICUBE_DUAL:
    NOTES[_n] = tr(
        "Sculpfun iCube Ultra Dual: scegli la voce del modulo montato adesso (diodo da 12 W o infrarosso da 1,2 W). "
        "Area 150 × 135 mm, anche sulla iCube Ultra normale quando hai montato il finecorsa del modulo infrarosso; qui "
        "è 135 × 135 per prudenza finché «Leggi dalla macchina» non legge quale lato è il corto. Collegala con il cavo "
        "USB: il Bluetooth serve all'app Sculpfun. Per cambiare modulo spegni la macchina e togli la chiavetta USB di "
        "sicurezza, poi cambia testa e voce in FreeLaserCut. Non ancora provata su una Dual vera: alla prima "
        "connessione fai la configurazione guidata.")
NOTES["Sculpfun iCube Ultra Dual 1.2W IR"] = NOTES["Sculpfun iCube Ultra Dual 1.2W IR"] + " " + tr(
    "Infrarosso: il raggio a 1064 nm non si vede. Tieni chiuso lo sportello ($safe=1, il valore di fabbrica); se lo "
    "apri usa occhiali che riportano 1064 nm, perché quelli per il laser blu di solito non bastano. Con l'infrarosso "
    "solo incisione (metalli, acrilico nero, plastiche, ceramica, pietra), niente taglio.")
# 0.19.4: la serie E1. Le tre voci sono la stessa macchina con un modulo diverso montato.
E1 = ("Sculpfun E1 12W", "Sculpfun E1 Pro 21W", "Sculpfun E1 3W IR")
for _n in E1:
    NOTES[_n] = tr(
        "Sculpfun E1 (anche Dual e Pro): scegli la voce del modulo montato adesso (12 W, Pro 21 W o infrarosso "
        "da 3 W); area 400 × 320 mm e 600 mm/s già impostati. Prima di collegare: chiavetta USB di sicurezza "
        "inserita nella macchina, fungo di emergenza sbloccato (si gira in senso orario), coperchio chiuso e "
        "driver CH340 installato, altrimenti la scheda non risponde o il lavoro non parte. All'accensione la "
        "macchina fa l'homing da sola. La telecamera del coperchio ha un cavo USB suo (quello con due spine "
        "uguali): collegalo al PC e sceglila nel pannello Camera; se la luce interna abbaglia la calibrazione, "
        "abbassala dalla console con «$light/duty=200» (da 0 a 1000). Via Wi-Fi: rete «Sculpfun E1», password "
        "12345678, indirizzo 192.168.4.1, porta 8080. Il rullo e il mandrino Sculpfun girano sull'asse A: il "
        "rotativo di FreeLaserCut usa l'asse Y e non li comanda. Non ancora provato su una E1 vera: alla prima "
        "connessione fai la configurazione guidata, che controlla l'angolo dello 0 e il verso delle frecce.")
# 0.23.7: la serie S30 Ultra. Le tre voci sono la stessa macchina con una testa diversa montata.
S30U = ("Sculpfun S30 Ultra 11W", "Sculpfun S30 Ultra 22W", "Sculpfun S30 Ultra 33W")
for _n in S30U:
    NOTES[_n] = tr(
        "Sculpfun S30 Ultra: scegli la voce della testa montata adesso (11, 22 o 33 W); telaio, scheda e "
        "alimentatore sono gli stessi e per cambiare potenza si cambia solo la testa. Area vera 590 × 595 mm con i "
        "finecorsa (Sculpfun la vende come 600 × 600, qui per prudenza si usa quella vera): se la scheda dichiara "
        "600 × 600, prima di lavorare vicino ai bordi lontani fai il Contorno. Prima di collegare: alimentatore "
        "acceso, chiave girata e fungo di "
        "emergenza sbloccato (si gira in senso orario), altrimenti la macchina non parte. Collegala con il cavo "
        "USB: il Bluetooth della scheda non è provato con FreeLaserCut. La pompa dell'aria è comandata dalla "
        "scheda: con «Air assist» acceso nel livello parte e si ferma da sola (M8 e M9). Di fabbrica la scheda "
        "limita la velocità a 6000 mm/min (100 mm/s): collegando la macchina, «Leggi dalla macchina» legge i "
        "valori veri. Non ancora provata su una S30 Ultra vera: alla prima connessione fai la configurazione "
        "guidata, che controlla l'angolo dello 0 e il verso delle frecce.")
# 0.23.9
NOTES["OMTech K40+ 40W CO2"] = tr(
    "OMTech K40+ (CO2 da 40 W): ha una scheda GRBL, quindi si collega con «Collega» come un laser normale, non con «Collega una K40 (scheda M2 Nano)». Area 300 × 200 mm, fino a 18.000 mm/min. Questa scheda non conosce il comando G55: scegliendo questo modello FreeLaserCut non lo usa. Il raggio di un laser CO2 non si vede: qui il Puntino non serve da puntatore, tienilo spento. Per comandare la potenza dal programma OMTech indica di girare la manopola della corrente tutta in senso orario. Valori dalla pagina ufficiale e dalla scheda di una K40+ vera.")
NOTES["SWIITOL E18 PRO 18W"] = tr(
    "SWIITOL E18 PRO (diodo da 18 W): valori letti dalla scheda di una macchina vera. Area 365 × 305 mm, la scheda accetta 35.000 mm/min in X e 20.000 in Y. Collegando la macchina, «Leggi dalla macchina» legge i valori della tua scheda.")
NOTES["Carverall JL9 (X1 Pro) 20W"] = tr(
    "Carverall JL9 (venduto anche come X1 Pro): scheda GRBL con chip USB CH340, area 300 × 300 mm e origine davanti a "
    "sinistra (dal manuale Carverall). Prima di collegare installa il driver CH340 e chiudi CutLabX o gli altri programmi "
    "del laser, che tengono occupata la porta. Carverall dichiara 15.000 mm/min sulla pagina del prodotto (20.000 in "
    "alcuni annunci): collegando la macchina e premendo «Leggi dalla macchina», velocità e area vere si leggono dalla "
    "scheda. Il Wi-Fi è pensato per l'app CutLabX e non è provato con FreeLaserCut: usa il cavo USB. Non ancora provato "
    "su un JL9 vero: alla prima connessione fai la configurazione guidata, che controlla l'angolo dello 0 e il verso "
    "delle frecce.")
# 0.23.11
NOTES["Artilume T1-P 7W"] = tr(  # 0.23.15
    "Artilume T1-P: area 150 × 200 mm e 10.000 mm/min, come li scrive la scheda. La potenza del modulo laser non si "
    "legge dalla scheda e il produttore non la scrive nella sua pagina: questa voce è per il modulo da 7 W. Se il tuo "
    "è diverso, correggi la potenza nella scheda Macchina.")
NOTES["Carverall K15 Pro 7W / 12W"] = tr(
    "Carverall K15 Pro (diodo da 7 W o 12 W): area 200 × 300 mm come la scrive la scheda (Carverall la indica come 300 × 200, formato A4). La scheda accetta 7.000 mm/min, anche se la pagina del prodotto dichiara 15.000: collegando la macchina e premendo «Leggi dalla macchina» si leggono i valori della tua scheda. Prima di collegare chiudi CutLabX o gli altri programmi del laser, che tengono occupata la porta. Il Wi-Fi è pensato per l'app CutLabX e non è provato con FreeLaserCut: usa il cavo USB.")
# spot del laser (mm) dichiarato dal produttore, dove è diverso dal valore comune (0,08 × 0,10)
for _n, (_ax, _ay) in AREA_NOTE.items():
    _bx, _by = next((c[2], c[3]) for c in CATALOG if c[0] == _n)
    NOTES.setdefault(_n, tr("Area dichiarata dal produttore {0} × {1} mm: qui {2} × {3} per prudenza, perché non è "
                            "indicato quale lato è l'asse X. Collegando la macchina, l'area vera si legge dalla scheda.",
                            _ax, _ay, _bx, _by))
NOTES["Sculpfun S6 Pro"] = tr(  # 0.25.1
    "Sculpfun S6 Pro: non ha i finecorsa, quindi lo zero è il punto dove si trova la testa quando accendi la macchina. "
    "Prima di accendere porta la testa nell'angolo davanti a sinistra.")
NOTES["Atomstack Maker A10 V2"] = NOTES["Atomstack Maker A5 V2"] = tr(  # 0.23.11
    "Atomstack Maker A5 V2 e A10 V2: area 400 × 400 mm e 24000 mm/min dalle schede dei rivenditori (la pagina del "
    "prodotto Atomstack non c'è più); appena colleghi la macchina valgono area e velocità lette dalla scheda. Si "
    "collega con il cavo USB (chip CH340: il driver è nella pagina dei download di Atomstack). Fuoco fisso: regolalo "
    "con la lamina in dotazione. Non ancora provata su una macchina vera: se qualcosa non torna, manda un rapporto.")
NOTES["Atomstack A70 Max"] = NOTES["Atomstack A70 Max"] + " " + tr(
    "Velocità massima dichiarata 400 mm/s (24.000 mm/min), senza dire se di incisione o di spostamento.")
NOTES["Atomstack X30 Pro / S30 Pro / A30 Pro"] = tr(
    "X30 Pro, S30 Pro e A30 Pro sono lo stesso modello con tre nomi. La scheda non scrive la marca: collegando la "
    "macchina FreeLaserCut la riconosce dalla versione del firmware e dall'area di lavoro. La velocità massima "
    "(6000 mm/min) è quella letta dalla scheda su due macchine vere; Atomstack non la dichiara.")
SPOTS = {"Mecpow X3 5W": (0.05, 0.07), "Mecpow X3 Pro 10W": (0.06, 0.08), "Mecpow X4 22W / X4 Pro 22W": (0.08, 0.10),
         "Mecpow X4 Pro 40W": (0.10, 0.15), "Mecpow X5 Pro 33W": (0.08, 0.10), "Mecpow X5 22W": (0.08, 0.10), "iKier X5 Pro 5W": (0.06, 0.06),
         "ATEZR P20 Plus 20W": (0.08, 0.06), "iKier K1 Pro Max 48W": (0.10, 0.15),
         "iKier K1 Pro 24W": (0.08, 0.06), "Acmer P1 S Pro 6W": (0.06, 0.06),  # 0.23.19: pagine ufficiali
         "Acmer S2 Pro 36W": (0.08, 0.10), "Acmer S2 Pro 48W": (0.08, 0.10),  # 0.25.0
         "Creality Falcon A1C (5W / 10W)": (0.08, 0.20),  # 0.23.19: dati di Creality all'uscita (3dprintingindustry.com), «circa 0,08 × 0,20»
         "Atomstack A12 Pro 12W": (0.06, 0.06),
         "LUNYEE 4040 (5,5W / 10W)": (0.07, 0.07),  # 0.23.18: tabella della pagina ufficiale
         "Longer Ray5 Mini": (0.04, 0.04),
         "Mecpow X3S 7W": (0.05, 0.07), "Mecpow X3S 12W": (0.06, 0.08),
         "Creality CR-Laser Falcon 5W": (0.06, 0.06),
         "Acmer S1 (2,5W / 3,5W / 6W)": (0.06, 0.06), "Sculpfun SF-A9 40W": (0.10, 0.15),
         "Sculpfun iCube Pro Max 10W": (0.08, 0.08), "Sculpfun iCube Ultra 12W": (0.08, 0.08),
         "Sculpfun iCube Ultra Dual 12W": (0.08, 0.08), "Sculpfun iCube Ultra Dual 1.2W IR": (0.03, 0.03),
         "VEVOR A7 5W": (0.08, 0.08),
         "Atomstack A5 Pro": (0.08, 0.08), "Creality Falcon A1 10W": (0.06, 0.08), "Creality Falcon A1 Pro 20W": (0.08, 0.10),
         "Creality Falcon2 Pro 22W / 40W": (0.08, 0.12), "Creality Falcon2 Pro 60W": (0.08, 0.15),
         "Creality Falcon2 12W": (0.06, 0.08), "Enjoywood CEL-E10 Pro 10W": (0.06, 0.06),  # 0.23.15
         "Two Trees TTS-10 Pro": (0.08, 0.08), "Two Trees TTS-20 Pro": (0.13, 0.145),
         "AlgoLaser Alpha 22W": (0.16, 0.14), "AlgoLaser Alpha MK2 20W": (0.16, 0.14),
         "AlgoLaser Alpha MK2 40W": (0.175, 0.15), "AlgoLaser Delta 22W": (0.16, 0.14),
         "Genmitsu Jinsoku LC-40": (0.08, 0.05), "Genmitsu L8 20W": (0.07, 0.13), "Genmitsu L8 40W": (0.07, 0.13),
         "Longer Ray5 5W": (0.08, 0.08), "Longer Ray5 10W": (0.06, 0.06), "Longer Ray5 20W": (0.08, 0.10),
         "Acmer P2 10W": (0.06, 0.08), "Acmer P2 20W": (0.08, 0.10), "Acmer P2 33W": (0.08, 0.10),
         "Acmer P3 24W": (0.06, 0.08), "Acmer P3 48W": (0.08, 0.10), "Acmer P3 2W IR": (0.02, 0.02),
         "Acmer P3 2-in-1 (diodo + IR)": (0.06, 0.04), "Sculpfun C1 3W": (0.04, 0.04), "Sculpfun C1 6W": (0.06, 0.06),
         "Longer Ray5 40W": (0.10, 0.15), "Atomstack Swift 7W": (0.08, 0.04), "Atomstack Swift 12W": (0.08, 0.04),
         "Sculpfun E1 12W": (0.04, 0.06), "Sculpfun E1 Pro 21W": (0.06, 0.08), "Sculpfun E1 3W IR": (0.03, 0.03),
         # 0.23.7: pagine ufficiali Sculpfun (11 W 0,08 × 0,08; 22 e 33 W 0,08 × 0,10)
         "Sculpfun S30 Ultra 11W": (0.08, 0.08), "Sculpfun S30 Ultra 22W": (0.08, 0.10),
         "Sculpfun S30 Ultra 33W": (0.08, 0.10),
         # 0.23.16: pagine ufficiali (SOURCES)
         "TOOCAA L2 10W": (0.08, 0.18), "TOOCAA L2 20W": (0.15, 0.27),
         "Longer Ray5 MiniS 10W": (0.06, 0.06), "Longer Ray5 MiniS 5,5W": (0.08, 0.08),
         "Laservii M1s 12W": (0.05, 0.08), "Laservii M1s 24W": (0.08, 0.10),
         "Elegoo Phecda 10W": (0.06, 0.06), "Elegoo Phecda 20W": (0.07, 0.13),  # 0.23.17
         "Sculpfun S6 Pro": (0.08, 0.08), "NEJE Max 4 E80 24W": (0.09, 0.09),  # 0.25.1
         "AlgoLaser DIY KIT 5W": (0.04, 0.09), "AlgoLaser DIY KIT 10W": (0.05, 0.10)}
# velocità della porta seriale dichiarata dal produttore, dove non è la solita (115200)
BAUD = {"Atomstack Swift 7W": 460800, "Atomstack Swift 12W": 460800, "Atomstack Hurricane 55W CO2": 460800}
# correzione della scansione avanti e indietro dichiarata dal produttore: [velocità mm/min, sfasamento mm]
# (Acmer P3: dai profili ufficiali; nel file è metà dello sfasamento, qui l'intero)
_P3_SCAN = [[6000.0, 0.14], [12000.0, 0.16], [18000.0, 0.12], [24000.0, 0.12], [30000.0, 0.16], [36000.0, 0.16],
            [42000.0, 0.16], [48000.0, 0.16]]
SCAN = {n: _P3_SCAN for n in ("Acmer P3 24W", "Acmer P3 48W", "Acmer P3 2W IR", "Acmer P3 2-in-1 (diodo + IR)")}
ACCEL = {n: 3000.0 for n in SCAN}  # mm/s² dai profili ufficiali Acmer
# Angolo dello 0 già noto per un modello (il profilo parte con gli assi che ne seguono). Oggi nessuno.
# 0.21.1–0.23.7: qui c'era il Falcon A1 10W con lo 0 «dietro a sinistra», messo sulla parola del rapporto 2E95 (Sengir).
# 0.23.8: la foto mandata da Roberto C. il 29/11/2026 (rapporto 2BAF) mostra che con $H la testa va DAVANTI a sinistra:
# Y cresce verso il fondo, come negli altri laser. Con «bl» il piano partiva ribaltato avanti/dietro. Voce tolta: il
# Falcon A1 parte come tutti (0 davanti a sinistra) e la prova delle frecce decide. Non rimetterla senza una foto.
CORNER = {}
# 0.23.11 (Roberto C., Falcon A1 10W, 30/11: con il programma del produttore dopo l'homing la testa va dietro a sinistra,
# così la camera sul coperchio vede il piano senza la testa): parcheggio dopo l'homing di partenza
PARK_AFTER_HOME = {"Creality Falcon A1 10W": "bl"}
ACCEL.update({n: 3000.0 for n in _P2})
ACCEL.update({n: 1000.0 for n in E1})  # $120/$121 di fabbrica (tabella di diode-laser-wiki.com, vedi CATALOG)
# 0.21.2: accelerazione 500 della tabella dei parametri Sculpfun «iCube Ultra Engraving Parameter» (è un valore per
# un altro programma di incisione, non della scheda): serve solo alla stima dei tempi
ACCEL.update({n: 500.0 for n in ("Sculpfun iCube Ultra 12W",) + ICUBE_DUAL})
ACCEL.update({n: 1000.0 for n in S30U})  # 0.23.7: $120/$121 di fabbrica (vedi CATALOG)
ACCEL["iKier K1 Pro Max 48W"] = 1000.0  # 0.23.17: il più basso di $120/$121 della scheda vera (LASER-294C)
ACCEL.update({"OMTech K40+ 40W CO2": 1500.0, "SWIITOL E18 PRO 18W": 1000.0})  # 0.23.9: il più basso di $120/$121
ACCEL["Carverall K15 Pro 7W / 12W"] = 240.0  # 0.23.11: il più basso di $120/$121 della scheda vera (LASER-8E0D)
# 0.23.7: aree con cui una S30 Ultra si presenta ($130 × $131): quella vera dichiarata da Sculpfun, anche con X e Y
# scambiati, e la corsa di fabbrica della scheda. 600 × 600 è anche l'area di un altro modello del catalogo: lì la
# S30 Ultra si propone da sola soltanto se la scheda ha ancora velocità e passi di fabbrica (_S30U_FACTORY).
S30U_AREAS = ((590, 595), (595, 590), (600, 600))
_S30U_FACTORY = ((110, 6000.0), (111, 6000.0), (100, 80.0), (101, 80.0))
# 0.22.4: le schede degli Atomstack X30 Pro non scrivono la marca: in $I rispondono solo «[VER:1.1h.2022070601:]» e
# «[OPT:VZ,15,128]», con l'area 400 × 400 (due macchine vere, rapporti del 18/11 e del 23/11/2026). Con queste tre cose
# insieme il riconoscimento propone l'X30 Pro e lascia fra i candidati X20 Pro e X40 Pro, che hanno la stessa area (se
# montino la stessa scheda non si sa: nessun rapporto). L'affidabilità resta «media».
ATOM_400 = ("Atomstack X30 Pro / S30 Pro / A30 Pro", "Atomstack X20 Pro / S20 Pro / A20 Pro",
            "Atomstack X40 Pro / S40 Pro / A40 Pro")
_ATOM_VER = re.compile(r"\[VER:1\.1H\.2022070601:")
_ATOM_OPT = re.compile(r"\[OPT:VZ,15,128\]")
# famiglie in cui la scheda è la stessa e cambia solo il modulo laser montato, che dalla scheda non si legge: quando
# l'area letta porta a tutta la famiglia e a nient'altro, il riconoscimento propone la prima voce e lo dice (0.19.4)
MECPOW_X5 = ("Mecpow X5 Pro 33W", "Mecpow X5 22W")  # 0.23.12: stesso telaio e stessa scheda, testa da 33 o 22 W
FAMILIES = (E1, ICUBE_DUAL, S30U, MECPOW_X5)
# 0.23.19 («Calibra gli assi»): modelli a struttura CoreXY, solo quelli per cui qui sopra c'è già una fonte ufficiale
# (Sculpfun E1: pagine ufficiali; Acmer P3: profilo ufficiale Acmer; Laservii M1s: pagina ufficiale). Su una CoreXY
# $100 e $101 sono dei due motori, non degli assi: la calibrazione li cambia sempre insieme e dello stesso fattore.
COREXY = frozenset(E1 + ("Acmer P3 24W", "Acmer P3 48W", "Acmer P3 2W IR", "Acmer P3 2-in-1 (diodo + IR)",
                         "Laservii M1s 12W", "Laservii M1s 24W"))
# comando che accende l'aria assistita, dove il profilo ufficiale del produttore non usa il solito M8 (0.19.2)
AIR_ON = {n: "M7" for n in _P2}
# 0.20.1: le schede Makerbase MKS DLC32 accendono l'uscita dell'aria con M7 (rapporti del 15/11/2026 da una DLC32
# V2.1 su un telaio fatto in casa; lo stesso comando del profilo ufficiale dell'Acmer P2, che monta la DLC32)
AIR_ON["Scheda Makerbase MKS DLC32"] = "M7"
AIR_BY_VENDOR = {"Makerbase": "M7"}
GENERIC = tr("Altro laser GRBL (si legge dalla macchina)")


# 0.23.11 (funzione in prova, rapporto FDBB di Valerio): incisori GALVO con firmware GRBL. Due specchi muovono il
# raggio su un campo fisso: niente homing, niente finecorsa. Stanno fuori da CATALOG (si vedono e si riconoscono solo
# con le funzioni in prova sbloccate) finché non sono provati su una macchina vera.
# Longer Nano Duo: dalla scheda vera (rapporto FDBB del 1/12/2026: «[Board:LGT Laser NanoDuo MAIN V1.2]»,
# «[Machine:NanoDuo]», $130/$131 = 160 × 140, $110/$111 = 300.000 mm/min, $22=0, 921600 baud) e dal file di
# configurazione della macchina che Longer mette sulla sua scheda SD (NanoDuo.lbdev): «M98» all'inizio
# e «M99» alla fine di ogni lavoro. Diodo blu 20 W + infrarosso 2 W: la sorgente si cambia dalla macchina (o con le
# macro «T0M6»/«T1M6» del file di Longer) e non sta nel lavoro: FreeLaserCut non la manda.
GALVO_CATALOG = (
    ("Longer Nano Duo (galvo)", "Longer", 160, 140, "20 W (450 nm) + 2 W (1064 nm)", 300000),
)
GALVO = {
    # 1/12 sera, G-code di lavori veri mandati da Valerio (blu e infrarosso, identici): «M98», poi «G4 P1» (un secondo
    # di attesa a laser spento) prima del lavoro, «M99» alla fine; solo G54. Lo 0 è davanti a sinistra (foto di
    # Valerio: il quadrato messo in basso a sinistra compare sul piano davanti a sinistra), X verso destra, Y verso il
    # fondo. La sorgente (blu/IR) NON è nel lavoro: si sceglie prima, dalla macchina; $I la dice («Wavelength»)
    "Longer Nano Duo (galvo)": {"baud": 921600, "job_start": "M98\nG4 P1", "job_end": "M99", "spot": (0.06, 0.06),
                                "accel": 800000.0, "keys": ("NANODUO",), "corner": "fl"},
}


def trial_on():
    """Funzioni in prova sbloccate? (False se le impostazioni non si possono leggere, per esempio fuori dal programma)"""
    try:
        from . import admin
        from .settings_store import app_settings

        return admin.unlocked(app_settings())
    except Exception:  # noqa: BLE001
        return False


def catalog_names(trial=None):
    """Modelli pronti: il B1 40W per primo, poi in ordine alfabetico, il generico per ultimo.
    0.23.11: con le funzioni in prova sbloccate anche i galvo (trial=None: lo chiede alle impostazioni)."""
    rows = CATALOG[1:] + (GALVO_CATALOG if (trial_on() if trial is None else trial) else ())
    rest = sorted((c[0] for c in rows), key=str.lower)
    return [CATALOG[0][0]] + rest + [GENERIC]


def galvo_model(text):
    """0.23.11: il nome del galvo riconosciuto dal testo di avvio e di $I, o "" (il testo va già in maiuscolo)."""
    for n, d in GALVO.items():
        if any(k in text for k in d["keys"]):
            return n
    return ""


def preset_profile(name):
    """Profilo pronto per un modello del catalogo (o generico): area, velocità e potenza indicativa."""
    if name == "Longer B1 40W":
        return MachineProfile()
    for n, vendor, bx, by, power, rate in GALVO_CATALOG:  # 0.23.11: galvo con firmware GRBL (in prova)
        if n == name:
            d = GALVO[n]
            p = MachineProfile(name=n, model=n, source=tr("valori di targa"), bed_x=float(bx), bed_y=float(by),
                               optical_power=power, max_rate_x=float(rate), max_rate_y=float(rate),
                               accel_x=d["accel"], accel_y=d["accel"], spot_x_mm=d["spot"][0], spot_y_mm=d["spot"][1],
                               rx_buffer=128, baud=d["baud"], homing=False, galvo=True, job_start=d["job_start"],
                               job_end=d["job_end"], air_on="", air_off="", z_motor=False, af_probe=False,
                               no_g55=True, origin_corner=d["corner"], invert_x=False, invert_y=False,
                               tested_x=True, tested_y=True, axes_tested=True, negative_space=False)
            return p
    for n, vendor, bx, by, power, rate in CATALOG:
        if n == name:
            sx, sy = SPOTS.get(n, (0.08, 0.10))
            p = MachineProfile(name=n, model=n, source=tr("valori di targa"), bed_x=float(bx), bed_y=float(by),
                               optical_power=power, max_rate_x=float(rate), max_rate_y=float(rate),
                               accel_x=ACCEL.get(n, 1500.0), accel_y=ACCEL.get(n, 1500.0), spot_x_mm=sx,
                               spot_y_mm=sy, rx_buffer=128, no_g55=n in NO_G55, baud=BAUD.get(n, 115200),
                               air_on=AIR_ON.get(n, "M8"), scan_offsets=[list(x) for x in SCAN.get(n, [])])
            if n in CORNER:  # assi non provati: seguono l'angolo, e l'homing li ricalcola se le coordinate sono negative
                p.origin_corner = CORNER[n]
                p.invert_x, p.invert_y = MachineProfile.corner_inversion(CORNER[n], None)
            p.park_after_home = PARK_AFTER_HOME.get(n, "")  # 0.23.11
            return p
    return MachineProfile(name=tr("Laser GRBL"), model=tr("Laser GRBL"), source=tr("valori di targa"), bed_x=400.0,
                          bed_y=400.0, optical_power="", max_rate_x=10000.0, max_rate_y=10000.0, accel_x=1000.0,
                          accel_y=1000.0, spot_x_mm=0.10, spot_y_mm=0.10)


@dataclass
class PortInfo:
    device: str
    description: str = ""
    vid: int = None
    pid: int = None
    manufacturer: str = ""
    chip: str = ""
    driver: str = ""  # famiglia: wch / silabs / ftdi / native / arduino
    likely: bool = False
    system: bool = False  # 0.21.2: porta del sistema (Bluetooth, cuffie, console di debug del Mac): non è un laser

    def vid_pid(self):
        return f"{self.vid:04X}:{self.pid:04X}" if self.vid is not None and self.pid is not None else ""

    def label(self):
        bits = [self.device]
        if self.chip:
            bits.append(self.chip)
        elif self.description:
            bits.append(self.description)
        if self.system:
            bits.append(tr("non è un laser"))
        return " — ".join(bits)


# 0.21.2 (rapporto E698, Mac M1): porte seriali che il Mac crea da sé. Una scheda laser sul Mac è /dev/cu.usbserial-…,
# /dev/cu.usbmodem…, /dev/cu.wchusbserial… o /dev/cu.SLAB_USBtoUART: tutte con «usb» o «SLAB» nel nome
_SYSTEM_PORT_WORDS = ("bluetooth", "debug-console", "wlan-debug", "airpods", "headphone", "beats", "incoming-port")


def system_port(device, vid=None, platform=None):
    """True per le porte del sistema che non possono essere un laser (Bluetooth, cuffie, console di debug)."""
    name = os.path.basename(str(device or "")).lower()
    if any(w in name for w in _SYSTEM_PORT_WORDS):
        return True
    platform = platform or sys.platform
    if platform == "darwin" and vid is None and name.startswith(("cu.", "tty.")):
        return "usb" not in name and "slab" not in name
    return False


def chip_for(vid, pid):
    if vid is None:
        return "", ""
    return USB_CHIPS.get((vid, pid)) or USB_CHIPS.get((vid, None)) or ("", "")


def describe_ports(comports=None, extra=None):
    """Porte seriali con chip e driver riconosciuti; le probabili schede laser per prime.
    extra: altre porte da aggiungere (0.20.9: su Linux quelle del driver WCH del produttore, /dev/ttyCH341USB*, che
    pyserial non elenca); di partenza si cercano da sole quando si leggono le porte del sistema."""
    if comports is None:
        try:
            from serial.tools import list_ports

            comports = list_ports.comports()
        except ImportError:
            comports = []
        if extra is None and sys.platform.startswith("linux"):
            from . import linux

            extra = linux.vendor_ttys()
    out = []
    seen = set()
    for p in comports:
        vid, pid = getattr(p, "vid", None), getattr(p, "pid", None)
        chip, drv = chip_for(vid, pid)
        desc = getattr(p, "description", "") or ""
        blob = f"{desc} {getattr(p, 'hwid', '') or ''}".upper()
        likely = bool(chip) or any(h in blob for h in ("CH340", "CH341", "CP210", "USB-SERIAL", "USB SERIAL", "ESP32"))
        if not chip:  # Windows a volte non dà VID/PID ma li scrive nella descrizione
            m = re.search(r"VID[:_=]([0-9A-F]{4}).*PID[:_=]([0-9A-F]{4})", blob)
            if m:
                vid, pid = int(m.group(1), 16), int(m.group(2), 16)
                chip, drv = chip_for(vid, pid)
        system = not likely and system_port(p.device, vid)
        out.append(PortInfo(p.device, desc, vid, pid, getattr(p, "manufacturer", "") or "", chip, drv, likely, system))
        seen.add(p.device)
    for dev in extra or []:
        if dev not in seen:
            seen.add(dev)
            out.append(PortInfo(dev, tr("CH341 (driver del produttore)"), None, None, "", "CH341", "wch", True))
    out.sort(key=lambda t: (not t.likely, t.system, t.device))  # 0.21.2: le porte del sistema in fondo
    return out


@dataclass
class Identification:
    vendor: str = ""
    model: str = ""
    family: str = ""  # GRBL 1.1 / grblHAL / FluidNC / Grbl_ESP32 / sconosciuto
    version: str = ""
    vendor_fw: str = ""
    board: str = ""
    baud: int = 115200
    rx_buffer: int = 0
    planner_blocks: int = 0
    bed: tuple = (0.0, 0.0)
    s_max: float = 0.0
    laser_mode: bool = None
    homing: bool = None
    confidence: str = "bassa"  # alta / media / bassa
    notes: list = field(default_factory=list)  # (livello, testo)
    candidates: list = field(default_factory=list)  # modelli del catalogo con la stessa area

    def name(self):
        if self.model:
            return self.model
        bx, by = self.bed
        size = f" {bx:g}×{by:g}" if bx and by else ""
        return f"{self.vendor or 'Laser GRBL'}{size}"

    def summary(self):
        bits = []
        if self.vendor_fw:
            bits.append(self.vendor_fw)
        if self.family:
            bits.append(f"{self.family} {self.version}".strip())
        if self.board:
            bits.append(tr("scheda {0}", self.board))
        if self.bed[0] and self.bed[1]:
            bits.append(tr("area {0:g}×{1:g} mm", self.bed[0], self.bed[1]))
        if self.rx_buffer:
            bits.append(tr("buffer {0} byte", self.rx_buffer))
        return " · ".join(bits)


def _num(settings, n):
    try:
        return float(settings.get(n, settings.get(str(n))))
    except (TypeError, ValueError):
        return None


def _family(ident, same):
    """I modelli con la stessa area sono una famiglia sola (stessa scheda, moduli laser diversi)? Allora propone
    il primo, lascia gli altri fra i candidati e dice che il modulo va confermato. -> True se l'ha fatto."""
    fam = next((f for f in FAMILIES if set(same) == set(f)), None)
    if fam is None:
        return False
    ident.model = fam[0]
    ident.candidates = list(fam)
    ident.notes.append(("info", tr("{0} riconosciuto dall'area di lavoro. Il modulo laser montato non si legge dalla "
                                    "scheda: se non è quello da {1}, scegli la voce giusta nell'elenco dei modelli "
                                    "({2}).", fam[0].rsplit(" ", 1)[0], next(c[4] for c in CATALOG if c[0] == fam[0]),
                                    ", ".join(fam[1:]))))
    return True


def identify(banner=(), info=(), settings=None, port=None, baud=115200):
    """Mette insieme gli indizi di porta, avvio, $I e $$."""
    settings = settings or {}
    ident = Identification(baud=baud)
    text = "\n".join(list(banner) + list(info))
    up = text.upper()
    # famiglia e versione del firmware
    if "FLUIDNC" in up:
        ident.family = "FluidNC"
    elif "GRBLHAL" in up:
        ident.family = "grblHAL"
    elif "GRBL_ESP32" in up or "GRBL ESP32" in up:
        ident.family = "Grbl_ESP32"
    m = re.search(r"Grbl\s+(\d+\.\d+\w*)", text, re.I)
    if m and not ident.family:
        ident.family = "GRBL"
    if m:
        ident.version = m.group(1)
    m = re.search(r"\[VER:([^\]:]*)", text)
    if m and not ident.version:
        ident.version = m.group(1)
    m = re.search(r"\[OPT:[^,\]]*,(\d+),(\d+)", text)
    if m:
        ident.planner_blocks, ident.rx_buffer = int(m.group(1)), int(m.group(2))
    m = re.search(r"\[MSG:FW:([^|\]]*)(?:\|MB:([^\]]*))?", text)
    if m:
        ident.vendor_fw = m.group(1).strip()
        ident.board = (m.group(2) or "").strip()
    m = re.search(r"^\[(LGT[^\]]*)\]", text, re.M)
    if m and not ident.vendor_fw:
        ident.vendor_fw = m.group(1).strip()
    for vendor, keys in VENDORS:
        if any(k in up for k in keys):
            ident.vendor = vendor
            break
    # impostazioni
    bx, by = _num(settings, 130), _num(settings, 131)
    from .grbl_codes import bad_travel

    bad = bad_travel(settings)
    if bad:  # 0.17.2: area non credibile (es. $131=234500): non la uso per il piano né per riconoscere il modello
        if any(n == 130 for n, _ in bad):
            bx = None
        if any(n == 131 for n, _ in bad):
            by = None
        ident.notes.append(("warn", tr("La scheda dice {0}: non è un'area di lavoro credibile e FreeLaserCut non la usa. "
                                    "Controlla il valore nella scheda Macchina (tabella delle impostazioni) e "
                                    "correggilo con la misura vera del piano, in mm.",
                                    ", ".join(f"${n}={v}" for n, v in bad))))
    ident.bed = (bx or 0.0, by or 0.0)
    ident.s_max = _num(settings, 30) or 0.0
    lm, hm = _num(settings, 32), _num(settings, 22)
    ident.laser_mode = None if lm is None else lm >= 1
    ident.homing = None if hm is None else hm >= 1
    # 0.23.11: incisore galvo con firmware GRBL (rapporto FDBB): si riconosce dal nome che la scheda scrive in $I,
    # solo con le funzioni in prova sbloccate (senza, resta un «Laser GRBL» come nella 0.23.10)
    gm = galvo_model(up)
    if gm and trial_on():
        ident.model = gm
        ident.notes.append(("info", tr("{0}: incisore galvo, funzione in prova. FreeLaserCut mette all'inizio e alla "
                                       "fine di ogni lavoro i comandi che vuole la macchina; niente homing, il campo "
                                       "di lavoro è fisso. Per ora si usa solo il laser blu.", gm)))
    if gm and "WAVELENGTH:1064" in up:
        ident.notes.append(("warn", tr("La macchina ha acceso l'infrarosso (1064 nm): il raggio non si vede. Prima di "
                                       "lavorare con FreeLaserCut torna al laser blu dallo schermo della macchina e "
                                       "indossa gli occhiali giusti.")))
    # modello
    if ident.vendor == "Longer" and bx and by and abs(bx - 450) <= 15 and abs(by - 440) <= 15:
        ident.model = "Longer B1 40W"
        ident.notes.append(("info", tr("Longer B1 riconosciuto da firmware e area di lavoro. La potenza del modulo non si "
                                    "legge dalla scheda: confermala nel nome (20, 30 o 40 W).")))
    # 0.19.5: la scheda della E1 lo scrive lei («[VER:…:Sculpfun E1]» in $I, «[MSG:Using machine: Sculpfun E1]»
    # all'avvio: firmware ufficiale V1.0.5): la famiglia si sceglie da lì, anche se l'area letta non torna
    if not ident.model and re.search(r"SCULPFUN\s+E1\b", up):
        ident.vendor = "Sculpfun"
        ident.model = E1[0]
        ident.candidates = list(E1)
        ident.notes.append(("info", tr("Sculpfun E1 riconosciuta dalla scheda. Il modulo laser montato non si legge dalla "
                                       "scheda: se non è quello da 12 W, scegli la voce giusta nell'elenco dei modelli "
                                       "({0}).",
                                       ", ".join(E1[1:]))))
        if bx and by and not any(abs(bx - a) <= 2 and abs(by - b) <= 2 for a, b in ((400, 320), (320, 400))):
            ident.notes.append(("warn", tr("La scheda dice {0:g} × {1:g} mm di area di lavoro, la E1 di fabbrica "
                                           "400 × 320: controlla $130 e $131 nella scheda Macchina.", bx, by)))
    # 0.23.5 (rapporto 9917, Falcon A1 Pro 20W, firmware grblHAL v1.0.4): in $I c'è «[BOARD:A1 Pro Laser Master]» e
    # l'area della scheda è 363 × 273 ($130/$131, un po' più del piano di targa 358 × 268): il modello si sceglie dalla
    # scheda, non dall'area. In Wi-Fi questa macchina non parla GRBL (vedi wifi_setup.creality_net)
    if not ident.model and "A1 PRO LASER MASTER" in up:
        ident.vendor = "Creality"
        ident.model = "Creality Falcon A1 Pro 20W"
        ident.notes.append(("info", tr("Creality Falcon A1 Pro riconosciuto dalla scheda. Con FreeLaserCut si usa con "
                                       "il cavo USB: in Wi-Fi questa macchina usa un sistema suo di Creality.")))
    # 0.23.11 (Jens, rapporto LASER-B4B7 e file del 1/12): la Ortur R2 scrive in $I «[MODEL:Ortur R2]» e
    # «[PRODUCER:ORTUR]». Il modulo non si legge: con 300 × 190 è quello da 20 W, altrimenti quello da 10 W
    if not ident.model and re.search(r"MODEL:\s*ORTUR\s+R2\b", up):
        ident.vendor = "Ortur"
        venti = bool(by) and abs(by - 190) <= 2 and abs((bx or 300) - 300) <= 2
        ident.model = "Ortur R2 Smart 20W" if venti else "Ortur R2 Smart 10W / 1.3W IR"
        ident.candidates = ["Ortur R2 Smart 10W / 1.3W IR", "Ortur R2 Smart 20W"]
        ident.notes.append(("info", tr("Ortur R2 riconosciuta dalla scheda. Il modulo laser montato non si legge dalla "
                                       "scheda: se non è quello giusto, scegli l'altra voce nell'elenco dei modelli.")))
    # 0.22.4: scheda Atomstack che non dice la marca (vedi ATOM_400)
    by_firmware = False
    if (not ident.vendor and not ident.model and bx and by and abs(bx - 400) <= 2 and abs(by - 400) <= 2
            and _ATOM_VER.search(up) and _ATOM_OPT.search(up)):
        by_firmware = True
        ident.vendor = "Atomstack"
        ident.model = ATOM_400[0]
        ident.candidates = list(ATOM_400)
        ident.notes.append(("info", tr("Atomstack X30 Pro riconosciuto dalla versione del firmware e dall'area di "
                                       "lavoro (la scheda non scrive la marca). Il modulo laser montato non si legge "
                                       "dalla scheda: se non è quello da 33 W, scegli la voce giusta nell'elenco dei "
                                       "modelli ({0}).", ", ".join(ATOM_400[1:]))))
    if ident.vendor and not ident.model and bx and by:
        def gap(n, cx, cy):  # distanza dall'area del catalogo o da quella dichiarata (anche con X e Y scambiati)
            ax, ay = AREA_NOTE.get(n, (cx, cy))
            return min(abs(bx - c1) + abs(by - c2) if abs(bx - c1) <= 15 and abs(by - c2) <= 15 else math.inf
                       for c1, c2 in ((cx, cy), (ax, ay), (ay, ax)))

        same = [n for n, v, cx, cy, *_ in CATALOG if v == ident.vendor and gap(n, cx, cy) < math.inf]
        if len(same) > 1:  # più modelli simili: tengo quelli con l'area più vicina
            best = min(gap(n, cx, cy) for n, v, cx, cy, *_ in CATALOG if n in same)
            same = [n for n, v, cx, cy, *_ in CATALOG if n in same and gap(n, cx, cy) <= best + 0.5]
        if len(same) > 1 and any(n not in SOLO_ELENCO for n in same):
            same = [n for n in same if n not in SOLO_ELENCO]  # 0.23.15: vedi SOLO_ELENCO
        if len(same) == 1:
            ident.model = same[0]
        elif same and not _family(ident, same):
            ident.candidates = same
            ident.notes.append(("info", tr("Area di lavoro come: {0}. Scegli il modello giusto nell'elenco.",
                                           ", ".join(same))))
    # 0.23.7: S30 Ultra. La scheda non scrive la marca e il catalogo tiene l'area vera (590 × 595), non la corsa
    # che la scheda dichiara (600 × 600): il confronto qui sotto, che guarda solo l'area del catalogo, non la vedrebbe
    if (not ident.vendor and not ident.model and bx and by
            and any(abs(bx - a) <= 2 and abs(by - b) <= 2 for a, b in S30U_AREAS)):
        others = [n for n, v, cx, cy, *_ in CATALOG if n not in S30U and abs(bx - cx) <= 2 and abs(by - cy) <= 2]
        factory = all(abs((_num(settings, n) or 0.0) - v) < 0.5 for n, v in _S30U_FACTORY)
        if not others or factory:
            _family(ident, list(S30U))
            if others:
                by_firmware = True  # affidabilità al più «media»: la marca non l'ha detta la scheda
                ident.candidates = list(S30U) + others
                ident.notes.append(("info", tr("Con quest'area c'è anche: {0}. La S30 Ultra è proposta perché "
                                               "velocità e passi della scheda sono quelli di fabbrica Sculpfun: "
                                               "controlla che sia quella giusta.", ", ".join(others))))
            else:
                ident.notes.append(("info", tr("Modello riconosciuto solo dall'area di lavoro ({0:g} × {1:g} mm): "
                                               "controlla che sia quello giusto.", bx, by)))
        else:
            ident.candidates = list(S30U) + others
            ident.notes.append(("info", tr("Area di lavoro come: {0}. Scegli il modello giusto nell'elenco.",
                                           ", ".join(ident.candidates))))
    if not ident.vendor and not ident.model and not ident.candidates and bx and by:
        same = [n for n, v, cx, cy, *_ in CATALOG if abs(bx - cx) <= 2 and abs(by - cy) <= 2]
        if len(same) > 1 and any(n not in SOLO_ELENCO for n in same):
            # 0.23.17: anche senza marca una voce «solo elenco» non toglie il posto a quella che c'era (l'Atomstack
            # A12 Pro ha la stessa area della SWIITOL E18 PRO, riconosciuta da una scheda vera: LASER-9085)
            same = [n for n in same if n not in SOLO_ELENCO]
        if len(same) == 1:
            ident.model = same[0]
            ident.notes.append(("info", tr("Modello riconosciuto solo dall'area di lavoro ({0:g} × {1:g} mm): "
                                           "controlla che sia quello giusto.", bx, by)))
        elif same and _family(ident, same):
            ident.notes.append(("info", tr("Modello riconosciuto solo dall'area di lavoro ({0:g} × {1:g} mm): "
                                           "controlla che sia quello giusto.", bx, by)))
        elif same:
            ident.candidates = same
            # 0.23.12: come quando la marca si conosce, si dice che c'è da scegliere (prima l'elenco arrivava muto)
            ident.notes.append(("info", tr("Area di lavoro come: {0}. Scegli il modello giusto nell'elenco.",
                                           ", ".join(same))))
    if ident.model in S30U and bx and by and (max(bx, by) > 597 or min(bx, by) > 592):  # 0.23.7
        ident.notes.append(("info", tr("La scheda dichiara {0:g} × {1:g} mm di corsa, ma Sculpfun dà 590 × 595 mm di "
                                       "area vera con i finecorsa: prima di lavorare vicino ai bordi lontani fai il "
                                       "Contorno, oppure scrivi le misure vere in $130 e $131 (scheda Macchina).",
                                       bx, by)))
    if ident.vendor in AIR_BY_VENDOR:  # 0.20.1
        ident.notes.append(("info", tr("Air assist: su queste schede l'aria si accende di solito con {0}. Se la pompa non "
                                       "parte, controlla il comando in Macchina → Air assist e provalo con il "
                                       "pulsante Aria.", AIR_BY_VENDOR[ident.vendor])))
    # affidabilità
    score = (2 if ident.vendor else 0) + (1 if ident.family else 0) + (1 if bx and by else 0) + (1 if ident.board else 0)
    ident.confidence = "alta" if score >= 4 else "media" if score >= 2 else "bassa"
    if by_firmware and ident.confidence == "alta":
        ident.confidence = "media"  # la marca non l'ha detta la scheda
    # avvisi utili
    if not text.strip() and not settings:
        ident.notes.append(("warn", tr("La scheda non ha risposto: controlla che sia accesa, il cavo e il driver USB.")))
    if ident.family == "FluidNC":
        ident.notes.append(("info", tr("FluidNC: lo streaming GRBL funziona; alcune impostazioni stanno nel file "
                                    "config.yaml e non compaiono in $$.")))
    if ident.family == "grblHAL":
        ident.notes.append(("info", tr("grblHAL: FreeLaserCut usa il buffer dichiarato dalla scheda per uno streaming più fluido.")))
    if ident.version.startswith("0."):
        ident.notes.append(("warn", tr("GRBL 0.9 o precedente: niente potenza dinamica M4; usa la potenza costante (M3).")))
    if ident.laser_mode is False:
        ident.notes.append(("warn", tr("Modalità laser spenta ($32=0): la testa si ferma a ogni cambio di potenza. "
                                    "Conviene $32=1.")))
    if ident.s_max and ident.s_max != 1000:
        ident.notes.append(("info", tr("Scala potenza S0–S{0:g}: FreeLaserCut la usa da sola.", ident.s_max)))
    if ident.homing is False:
        ident.notes.append(("info", tr("Homing disattivato: l'origine sarà dove si trova la testa all'accensione.")))
    if port is not None and port.driver in ("wch", "silabs", "ftdi"):
        ident.notes.append(("ok", tr("Chip USB {0}: driver «{1}» funzionante.", port.chip, DRIVERS[port.driver][0])))
    # 0.23.12 (Jens, Ortur R2; M3): solo un'informazione, FreeLaserCut non cambia niente da solo
    try:
        idle = float(settings.get(1, settings.get("1")))
    except (TypeError, ValueError):
        idle = None
    if idle is not None and 0 <= idle < 255:
        ident.notes.append(("info", tr("Da fermi la scheda toglie corrente ai motori ($1 = {0:g}). Nelle calibrazioni "
                                       "con la telecamera puoi tenerli alimentati con la casella «Tieni alimentati i "
                                       "motori durante la calibrazione»: alla fine tutto torna com'era.", idle)))
    return ident


def base_profile(ident):
    """Profilo di partenza per la macchina riconosciuta (poi from_machine ci scrive i valori letti)."""
    if ident.model == "Longer B1 40W":
        p = MachineProfile()
    elif ident.model in catalog_names():
        p = preset_profile(ident.model)
        p.vendor_fw = ident.vendor_fw
    else:
        p = MachineProfile(name=ident.name(), model=ident.name(), optical_power="", spot_x_mm=0.10, spot_y_mm=0.10)
        p.vendor_fw = ident.vendor_fw
        if ident.vendor in AIR_BY_VENDOR:  # 0.20.1: scheda riconosciuta, modello no (telaio fatto in casa)
            p.air_on, p.air_off = AIR_BY_VENDOR[ident.vendor], "M9"
    p.baud = ident.baud
    return p


def build_profile(ident, settings, info, name=None):
    p = MachineProfile.from_machine(settings, list(info), base=base_profile(ident))
    if name:
        p.name = name
        # 0.23.17 (riesame della F, problema 3): il nome è l'etichetta scelta dalla persona, il modello resta quello
        # riconosciuto quando è nel catalogo (come quando si aggiunge un laser dall'elenco). Prima il modello prendeva
        # il nome scritto: un «Falcon di Stefano» diventava un modello sconosciuto e perdeva l'area di targa, e con
        # lei il controllo dell'area nelle calibrazioni
        if p.nominal_area() is None:
            p.model = name
    p.baud = ident.baud
    return p


# ---------------------------------------------------------------------- sonda
def _read_until(ser, deadline, done=None):
    lines = []
    while time.time() < deadline:
        raw = ser.readline()
        if not raw:
            continue
        line = raw.decode(errors="replace").strip()
        line = re.sub(r"<[^<>]*>", "", line).strip()  # report di stato infilati (ESP32)
        if not line:
            continue
        lines.append(line)
        if done and done(line):
            break
    return lines


def hard_reset(ser, pulse=0.12):
    """Riavvio di una scheda ESP32 dalle linee della porta USB, come il suo pulsante di reset (0.17.3).
    È la sequenza «hard reset» dello strumento ufficiale di programmazione delle ESP32: DTR spento (pin di avvio
    libero, la scheda riparte normale e non in programmazione), RTS acceso per un attimo (reset), poi spento.
    Con alcuni chip USB (visto con il CH9102) all'apertura della porta l'ESP32 resta in programmazione e GRBL non
    parte finché non si preme il pulsante. True se le linee si sono potute muovere."""
    if not hasattr(ser, "dtr") or not hasattr(ser, "rts"):
        return False
    try:
        ser.dtr = False
        ser.rts = True
        time.sleep(pulse)
        ser.rts = False
    except Exception:  # noqa: BLE001  porta che non gestisce le linee
        return False
    return True


def probe(port, bauds=_BAUDS, opener=None, settle=1.6, log=None):
    """Apre la porta e legge avvio, $I e $$.  Ritorna dict(baud, banner, info, settings) o None.

    opener(port, baud) -> oggetto tipo serial.Serial (per il simulatore e i test)."""
    from . import netport

    if netport.is_net(port):
        bauds = bauds[:1]  # in rete la velocità non conta
    if opener is None:
        import serial

        def opener(p, b):
            if netport.is_net(p):
                return netport.NetSerial.from_port(p)
            return serial.Serial(p, b, timeout=0.1, write_timeout=1)
    end_ok = lambda l: l == "ok" or l.startswith("error")  # noqa: E731
    sensible = lambda lines: any(end_ok(l) or l.startswith("[") or "grbl" in l.lower() for l in lines)  # noqa: E731
    reset_done = netport.is_net(port)  # in rete le linee della porta non ci sono
    for baud in bauds:
        if log:
            log(f"Provo {port} a {baud} baud…")
        try:
            ser = opener(port, baud)
        except Exception as exc:  # noqa: BLE001
            if log:
                from . import linux

                hint = linux.serial_hint(port, exc)
                log(f"Impossibile aprire {port}: {exc}" + (f"\n{hint}" if hint else ""))
            return None
        try:
            banner = _read_until(ser, time.time() + settle)  # le schede si riavviano all'apertura
            ser.write(b"\r\n\r\n")
            banner += _read_until(ser, time.time() + 0.4)
            ser.write(b"$I\n")
            info = _read_until(ser, time.time() + 2.5, end_ok)
            if not sensible(banner + info) and not reset_done:
                # 0.17.3: nessuna risposta sensata: forse un ESP32 rimasto in programmazione all'apertura della
                # porta. Un riavvio dalle linee DTR/RTS (una volta sola), poi riprovo; se la velocità è sbagliata
                # la scheda almeno ora sta girando GRBL e le velocità successive la trovano
                reset_done = True
                if hard_reset(ser):
                    if log:
                        log("Nessuna risposta: riavvio la scheda dalla porta USB (come il pulsante di reset)…")
                    banner += _read_until(ser, time.time() + 3.0)
                    ser.write(b"\r\n\r\n")
                    banner += _read_until(ser, time.time() + 0.4)
                    ser.write(b"$I\n")
                    info = _read_until(ser, time.time() + 2.5, end_ok)
            if not sensible(banner + info):
                continue  # niente di sensato: velocità sbagliata
            ser.write(b"$$\n")
            raw = _read_until(ser, time.time() + 4.0, end_ok)
            settings = {}
            for l in raw:
                m = re.match(r"^\$(\d+)=(.*)$", l)
                if m:
                    settings[int(m.group(1))] = m.group(2).strip()
            return dict(baud=baud, banner=[l for l in banner if l not in ("ok",)],
                        info=[l for l in info if l.startswith("[")], settings=settings)
        finally:
            try:
                ser.close()
            except Exception:  # noqa: BLE001
                pass
    return None
