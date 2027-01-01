# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.16 — La veste nuova del sito (Ale, 12/12/2026: «immagine da grande software», leggera e di effetto).

La pagina è un file solo (docs/index.html) con caratteri e schermate accanto. Qui si controlla quello che si può
rompere senza accorgersene guardandola:
A. struttura: marcatori chiusi bene, identificativi unici, un solo titolo principale;
B. ogni file citato dalla pagina esiste (immagini, caratteri, icone, anteprima dei link);
C. niente di caricato da fuori: nessun copione, foglio di stile, immagine o carattere di altri siti (lo promette il
   piè di pagina: niente cookie, tracciamenti, servizi esterni); l'unica richiesta è a GitHub per l'ultima versione;
D. due lingue: ogni schermata ha la sua gemella nell'altra lingua, e tutte si caricano solo quando servono (così
   non si scarica la schermata della lingua che non si vede);
E. collegamenti interni e schede: ogni «#qualcosa» e ogni aria-controls porta a un elemento che c'è;
F. caratteri: ogni file dichiarato c'è, con la sua licenza accanto; quello caricato per primo è quello del nome;
M. Lucio che si affaccia dietro le lettere: figure presenti e leggere, niente per chi ascolta la pagina, fermo con
   «riduci movimento» e a pagina nascosta (dove cadono i suoi occhi lo misura la prova nel browser, sui pixel);
L. le frasi in cima dicono che è per tutti i laser supportati, con i numeri contati dall'elenco delle macchine;
G. movimento: la scena iniziale si spegne con «riduci movimento», il nome si vede anche senza JavaScript e con i
   colori forzati di Windows; le copie del nome (linea di taglio, righe, scia) sono solo per l'occhio;
H. download: il pulsante grande e i tre pulsanti dei sistemi ci sono, e il pulsante grande scarica da solo soltanto
   dai file delle versioni su GitHub;
I. peso: pagina, schermate e caratteri restano leggeri;
X. guasti messi apposta su copie.
"""
import os
import re
import sys
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
results = []
VUOTI = {"meta", "link", "img", "br", "hr", "input", "source", "path", "circle", "rect", "line", "polyline", "polygon",
         "ellipse", "use", "stop"}
RILASCI = "https://github.com/fringuello79/FreeLaserCut/releases/download/"


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


with open(os.path.join(DOCS, "index.html"), encoding="utf-8") as fh:
    PAGINA = fh.read()


class Lettore(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.pila, self.errori, self.tag = [], [], []

    def handle_starttag(self, t, a):
        self.tag.append((t, dict(a)))
        if t not in VUOTI:
            self.pila.append(t)

    def handle_startendtag(self, t, a):
        self.tag.append((t, dict(a)))

    def handle_endtag(self, t):
        if t in VUOTI:
            return
        if not self.pila or self.pila[-1] != t:
            self.errori.append(f"chiusura di <{t}> fuori posto (aperto: <{self.pila[-1] if self.pila else '-'}>)")
            if t in self.pila:
                while self.pila and self.pila.pop() != t:
                    pass
        else:
            self.pila.pop()


def locale(ref):
    return not re.match(r"^(https?:|mailto:|data:|#|//)", ref)


def esame(pagina, esiste=None, peso=None):
    """Elenco dei difetti trovati (vuoto = tutto a posto). esiste(percorso relativo a docs) e peso(percorso) si
    possono sostituire nelle prove con i guasti."""
    esiste = esiste or (lambda rel: os.path.isfile(os.path.join(DOCS, rel)))
    peso = peso or (lambda rel: os.path.getsize(os.path.join(DOCS, rel)))
    out = []
    p = Lettore()
    p.feed(pagina)
    # A
    out += [f"A struttura: {e}" for e in p.errori[:3]]
    if p.pila:
        out.append(f"A struttura: marcatori rimasti aperti {p.pila[-3:]}")
    ids = [a["id"] for _, a in p.tag if a.get("id")]
    doppi = sorted({i for i in ids if ids.count(i) > 1})
    if doppi:
        out.append(f"A identificativi doppi: {doppi[:4]}")
    if sum(1 for t, _ in p.tag if t == "h1") != 1:
        out.append("A titolo principale: deve essercene uno solo")
    # B e C
    stile = "\n".join(re.findall(r"<style>(.*?)</style>", pagina, re.S))
    citati = set()
    for t, a in p.tag:
        for chiave in ("src", "href", "poster"):
            v = a.get(chiave)
            if not v or (t == "a" and chiave == "href"):
                continue
            if locale(v):
                citati.add(v.split("#")[0].split("?")[0])
            elif t in ("script", "img", "iframe", "video", "audio", "source") or (
                    t == "link" and a.get("rel") in ("stylesheet", "preload", "icon", "modulepreload")):
                out.append(f"C caricato da fuori: <{t}> {v[:60]}")
        if t == "meta" and a.get("property") in ("og:image",) and a.get("content", "").startswith("https://www.freelasercut.it/"):
            citati.add(a["content"][len("https://www.freelasercut.it/"):])
    for u in re.findall(r"url\(([^)]+)\)", stile):
        u = u.strip("\"'")
        if locale(u):
            citati.add(u)
        elif not u.startswith("data:"):
            out.append(f"C caricato da fuori: carattere o immagine nello stile {u[:60]}")
    if re.search(r"@import", stile):
        out.append("C caricato da fuori: @import nello stile")
    copioni = "\n".join(re.findall(r"<script(?![^>]*application/ld\+json)[^>]*>(.*?)</script>", pagina, re.S))
    fuori = set(re.findall(r"""fetch\(\s*["'](https?://[^/"']+)""", copioni))
    if fuori - {"https://api.github.com"}:
        out.append(f"C richieste ad altri siti: {sorted(fuori - {'https://api.github.com'})}")
    for rel in sorted(citati):
        if not esiste(rel):
            out.append(f"B file che manca: {rel}")
    # D
    img = [(a.get("class", ""), a.get("src", ""), a) for t, a in p.tag if t == "img"]
    for lingua, altra in (("en", "it"), ("it", "en")):
        for cl, src, a in img:
            if cl.split() == [lingua]:
                gemella = src.replace(f"-{lingua}.", f"-{altra}.")
                if gemella == src or not any(c.split() == [altra] and s == gemella for c, s, _ in img):
                    out.append(f"D due lingue: {src} non ha la gemella in «{altra}»")
                if a.get("loading") != "lazy":
                    out.append(f"D due lingue: {src} si scarica anche quando è nascosta (manca loading=lazy)")
                if not a.get("alt"):
                    out.append(f"D due lingue: {src} senza descrizione")
    if not any(c.split() == ["en"] for c, _, _ in img):
        out.append("D due lingue: nessuna schermata per lingua")
    # E
    insieme = set(ids)
    for t, a in p.tag:
        h = a.get("href", "")
        if t == "a" and h.startswith("#") and len(h) > 1 and h[1:] not in insieme:
            out.append(f"E collegamento interno a vuoto: {h}")
        for chiave in ("aria-controls", "aria-labelledby"):
            for v in a.get(chiave, "").split():
                if v not in insieme:
                    out.append(f"E {chiave} a vuoto: {v}")
    # F
    facce = re.findall(r"@font-face\{[^}]*\}", stile)
    if len(facce) < 2:
        out.append("F caratteri: dichiarazioni non trovate")
    for f in facce:
        if "font-display:swap" not in f:
            out.append("F caratteri: senza font-display:swap il testo resta invisibile mentre il carattere arriva")
    for nome in ("OFL-bricolage-grotesque.txt", "OFL-instrument-sans.txt"):
        if not esiste("fonts/" + nome):
            out.append(f"F caratteri: manca la licenza {nome}")
    primi = [a.get("href", "") for t, a in p.tag if t == "link" and a.get("rel") == "preload"]
    if primi != ["fonts/bricolage-wordmark.woff2"]:
        out.append(f"F caratteri: si carica per primo solo quello del nome, trovato {primi}")
    elif "crossorigin" not in re.search(r"<link rel=\"preload\"[^>]*>", pagina).group(0):
        out.append("F caratteri: il carattere caricato per primo vuole crossorigin, sennò si scarica due volte")
    # G
    if not re.search(r"@media \(prefers-reduced-motion:reduce\)\{[^@]*\.engrave", stile):
        out.append("G movimento: la scena non si spegne con «riduci movimento»")
    if not re.search(r"@media \(forced-colors:active\)\{\.wordmark\{color:CanvasText", stile):
        out.append("G movimento: con i colori forzati il nome sparisce")
    if "document.documentElement.classList.add('js')" not in pagina or not re.search(r"\.js \.engrave:not\(\.done\) \.wordmark", stile):
        out.append("G movimento: senza JavaScript il nome deve vedersi (la scena parte solo con la classe js)")
    copie = [a for t, a in p.tag if "wordmark" in a.get("class", "").split() and t != "h1"]
    if len(copie) != 5 or any(a.get("aria-hidden") != "true" for a in copie):
        out.append("G nome: le copie del nome servono solo all'occhio (linea di taglio, stacco, riflesso, righe, scia): cinque, tutte nascoste a chi ascolta la pagina")
    if not re.search(r"\.js \.engrave:not\(\.done\) \.wordmark\.gloss\{opacity:0;animation:gloss-anyway", stile):
        out.append("G nome: il riflesso deve vedersi anche se lo script si ferma")
    if not re.search(r"\.js \.engrave:not\(\.done\) \.wordmark\.kerf", stile) or "cut-anyway" not in stile:
        out.append("G nome: la linea di taglio deve vedersi anche senza JavaScript e, se lo script si ferma, dopo 5 secondi")
    # M — Lucio dietro le lettere: figure presenti e leggere, palco nascosto a chi ascolta, spento con «riduci movimento»
    figure = sorted(set(re.findall(r'"(lucio/[a-z_]+\.webp)"', copioni)))
    if len(figure) != 4:
        out.append(f"M Lucio: servono le quattro figure (fermo, saluta, volo a destra e a sinistra), trovate {figure}")
    for rel in figure:
        if not esiste(rel):
            out.append(f"B file che manca: {rel}")
        elif peso(rel) > 20_000:
            out.append(f"I peso: {rel} pesa {peso(rel) // 1024} KB")
    palco = [a for t, a in p.tag if a.get("id") == "lucio-stage"]
    if len(palco) != 1 or palco[0].get("aria-hidden") != "true":
        out.append("M Lucio: il palco c'è una volta sola ed è nascosto a chi ascolta la pagina")
    if not re.search(r"@media \(prefers-reduced-motion:reduce\)\{[^@]*\.lucio-stage\{display:none\}|@media \(prefers-reduced-motion:reduce\)\{[^@]*,\.lucio-stage\{display:none\}", stile) \
            or 'matchMedia("(prefers-reduced-motion: reduce)").matches) return;' not in copioni.split("lucio-stage")[1][:600]:
        out.append("M Lucio: con «riduci movimento» non deve comparire né scaricare le figure")
    if "document.hidden" not in copioni.split("lucio-stage")[1] or "IntersectionObserver" not in copioni.split("lucio-stage")[1]:
        out.append("M Lucio: non deve girare a pagina nascosta o quando il nome non è in vista")
    if 'class="raggio"' not in pagina or ".lucio.go .raggio{opacity:1" not in stile or 'classList.add("go")' not in copioni:
        out.append("M Lucio: il raggio del laser si accende solo mentre si muove")
    if re.search(r"opacity: ?fade|offset: ?0\.65", copioni.split("lucio-stage")[1]) or "g.out" not in copioni:
        out.append("M Lucio: esce dal bordo dello schermo, non svanisce")
    if "<img" in pagina[pagina.find('id="lucio-stage"'):pagina.find('id="lucio-stage"') + 200]:
        out.append("M Lucio: la figura si crea dallo script, così non si scarica niente finché non serve")
    # L — le frasi in cima: FreeLaserCut è per tutti i laser che supporta, e i numeri sono quelli dell'elenco
    mac = pagina[pagina.find('<section id="machines">'):]
    mac = mac[:mac.find("</section>")]
    righe = re.findall(r'<div class="m"><b>([^<]+)</b><span>([^<]+)</span></div>', mac)
    marche, modelli = len(righe), sum(len([x for x in m.split("·") if x.strip()]) for _, m in righe)
    cima = pagina[pagina.find('<section class="hero"'):]
    cima = cima[:cima.find("</section>")]
    for lingua, modello in (("it", r"Più di (\d+) modelli di (\d+) marche"), ("en", r"More than (\d+) models from (\d+) brands")):
        m = re.search(modello, cima)
        if not m:
            out.append(f"L in cima ({lingua}): manca la frase con modelli e marche")
        elif int(m.group(2)) != marche or not (int(m.group(1)) <= modelli < int(m.group(1)) + 10):
            out.append(f"L in cima ({lingua}): dice {m.group(1)} modelli e {m.group(2)} marche, l'elenco ne ha {modelli} e {marche}")
    solo = re.sub(r"<[^>]+>", "", cima)
    for frase in ("per i laser K40", "K40 laser software", "laser a diodo GRBL", "GRBL diode laser"):
        if frase in solo:
            out.append(f"L in cima: «{frase}» fa sembrare il programma fatto per un tipo solo di laser")
    if 'class="m k40"' not in mac or "laser a diodo</span></h2>" in mac or "diode laser</span></h2>" in mac:
        out.append("L macchine: il titolo non parla solo di diodi e il K40 è nell'elenco")
    # H
    for i in ("hero-dl", "download", "dl-linux", "dl-mac", "get", "engrave"):
        if i not in insieme:
            out.append(f"H download: manca l'elemento {i}")
    if f'indexOf("{RILASCI}") === 0' not in copioni:
        out.append("H download: il pulsante grande deve scaricare da solo soltanto dai file delle versioni su GitHub")
    # I
    if len(pagina.encode("utf-8")) > 330_000:
        out.append(f"I peso: pagina di {len(pagina.encode('utf-8')) // 1024} KB")
    for rel in sorted(citati):
        if esiste(rel):
            kb = peso(rel) / 1024
            if (rel.endswith(".webp") and kb > 160) or (rel.endswith(".woff2") and kb > 70):
                out.append(f"I peso: {rel} pesa {kb:.0f} KB")
    return out


difetti = esame(PAGINA)
for lettera, cosa in (("A", "struttura a posto: marcatori chiusi, identificativi unici, un solo titolo principale"),
                      ("B", "ogni file citato esiste"), ("C", "niente caricato da altri siti"),
                      ("D", "ogni schermata ha la gemella nell'altra lingua e si carica solo quando serve"),
                      ("E", "collegamenti interni e schede portano a elementi che ci sono"),
                      ("F", "caratteri con licenza, font-display:swap, quello del nome per primo"),
                      ("G", "movimento: riduci movimento, senza JavaScript, colori forzati"),
                      ("H", "download: pulsante grande, tre sistemi, scarico diretto solo dalle versioni su GitHub"),
                      ("M", "Lucio: quattro figure leggere, palco nascosto a chi ascolta, fermo con riduci movimento e a pagina nascosta"),
                      ("L", "in cima: per tutti i laser supportati, con i numeri dell'elenco delle macchine; K40 nell'elenco"),
                      ("I", "peso: pagina, schermate e caratteri leggeri")):
    miei = [d for d in difetti if d.startswith(lettera + " ")]
    check(f"{lettera} {cosa}", not miei, miei[:3])

schermate = sorted(set(re.findall(r'src="(screenshot/[^"]+)"', PAGINA)))
check("D le schermate per lingua sono quattordici (sette scene per due lingue)", len(schermate) == 14, schermate)
tot = sum(os.path.getsize(os.path.join(DOCS, s)) for s in schermate) / 1024
check(f"I tutte le schermate insieme sotto 1,5 MB ({tot:.0f} KB), e se ne scarica solo metà", tot < 1536)

# ------------------------------------------------------------------ X guasti messi apposta
UNA = schermate[0]
GUASTI = [
    ("una schermata che manca", PAGINA, lambda rel: rel != UNA and os.path.isfile(os.path.join(DOCS, rel)), None, "B file che manca"),
    ("un carattere che manca", PAGINA, lambda rel: "wordmark" not in rel and os.path.isfile(os.path.join(DOCS, rel)), None, "B file che manca"),
    ("un copione di un altro sito", PAGINA.replace("</body>", '<script src="https://cdn.example.org/a.js"></script></body>', 1), None, None, "C caricato da fuori"),
    ("un carattere preso da un altro sito", PAGINA.replace("url(fonts/bricolage-grotesque.woff2)", "url(https://fonts.example.org/b.woff2)", 1), None, None, "C caricato da fuori"),
    ("una richiesta a un servizio di statistiche", PAGINA.replace("</body>", '<script>fetch("https://stat.example.org/v")</script></body>', 1), None, None, "C richieste ad altri siti"),
    ("un identificativo doppio", PAGINA.replace('id="hero-dl"', 'id="get"', 1), None, None, "A identificativi doppi"),
    ("un marcatore non chiuso", PAGINA.replace("</section>", "", 1), None, None, "A struttura"),
    ("due titoli principali", PAGINA.replace("</body>", "<h1>x</h1></body>", 1), None, None, "A titolo principale"),
    ("schermata senza la gemella italiana", re.sub(r'<img class="it" src="screenshot/banco-it\.webp"[^>]*>', "", PAGINA, count=1), None, None, "D due lingue"),
    ("schermata nascosta che si scarica lo stesso", PAGINA.replace('height="900" loading="lazy">', 'height="900">', 1), None, None, "manca loading=lazy"),
    ("collegamento interno a una sezione che non c'è", re.sub(r'(<a[^>]*href=")#get"', r'\1#scarica-qui"', PAGINA, count=1), None, None, "E collegamento interno a vuoto"),
    ("scheda che comanda un pannello che non c'è", PAGINA.replace('aria-controls="ui-banco"', 'aria-controls="ui-bancone"', 1), None, None, "E aria-controls a vuoto"),
    ("carattere senza font-display", PAGINA.replace("font-display:swap", "font-display:block", 1), None, None, "F caratteri: senza font-display"),
    ("carattere caricato per primo senza crossorigin", PAGINA.replace('type="font/woff2" crossorigin>', 'type="font/woff2">', 1), None, None, "crossorigin"),
    ("scena che ignora «riduci movimento»", PAGINA.replace("@media (prefers-reduced-motion:reduce){.js .engrave", "@media (min-width:1px){.js .engrave", 1), None, None, "G movimento: la scena"),
    ("nome invisibile con i colori forzati", PAGINA.replace("@media (forced-colors:active){.wordmark{color:CanvasText", "@media (forced-colors:active){.wordmark{color:transparent", 1), None, None, "colori forzati"),
    ("numero di marche in cima diverso dall'elenco", re.sub(r"modelli di \d+ marche", "modelli di 97 marche", PAGINA, count=1), None, None, "L in cima (it)"),
    ("numero di modelli gonfiato", re.sub(r"More than \d+ models", "More than 990 models", PAGINA, count=1), None, None, "L in cima (en)"),
    ("in cima torna «per i laser K40»", PAGINA.replace("con il tuo laser. Niente", "per i laser K40. Niente", 1), None, None, "fa sembrare il programma"),
    ("in cima torna «laser a diodo GRBL»", PAGINA.replace("con il tuo laser. Niente", "con il tuo laser a diodo GRBL. Niente", 1), None, None, "fa sembrare il programma"),
    ("K40 tolto dall'elenco delle macchine", PAGINA.replace('class="m k40"', 'class="m"', 1).replace("<b>K40</b>", "<b>K40</b><i></i>", 1), None, None, "L macchine"),
    ("riflesso che resta spento se lo script si ferma", PAGINA.replace(".wordmark.gloss{opacity:0;animation:gloss-anyway 0s 5s forwards}", ".wordmark.gloss{opacity:0}", 1), None, None, "G nome: il riflesso"),
    ("una figura di Lucio che manca", PAGINA, lambda rel: rel != "lucio/saluta.webp" and os.path.isfile(os.path.join(DOCS, rel)), None, "B file che manca: lucio/saluta.webp"),
    ("figura di Lucio pesante", PAGINA, None, lambda rel: 90_000 if rel == "lucio/fermo.webp" else os.path.getsize(os.path.join(DOCS, rel)), "I peso: lucio/fermo.webp"),
    ("palco di Lucio letto da chi ascolta la pagina", PAGINA.replace('id="lucio-stage" aria-hidden="true"', 'id="lucio-stage"', 1), None, None, "M Lucio: il palco"),
    ("Lucio che ignora «riduci movimento»", PAGINA.replace(",.lucio-stage{display:none}", "{display:none}", 1), None, None, "M Lucio: con «riduci movimento»"),
    ("Lucio che gira anche a pagina nascosta", PAGINA.replace("!document.hidden && seen", "seen", 1), None, None, "M Lucio: non deve girare"),
    ("figura di Lucio scaricata subito", PAGINA.replace('<div class="lucio">', '<div class="lucio"><img src="lucio/fermo.webp" alt="">', 1), None, None, "M Lucio: la figura si crea"),
    ("raggio di Lucio sempre acceso", PAGINA.replace(".lucio.go .raggio{opacity:1", ".lucio .raggio{opacity:1", 1), None, None, "M Lucio: il raggio"),
    ("Lucio che si ferma in mezzo allo schermo invece di uscire", PAGINA.replace("{x: g.out, y: g.fs * 0.8, r: 14}", "{x: g.W, y: g.fs * 0.8, r: 14}", 1).replace("show(\"volo_sx\", {x: g.out,", "show(\"volo_sx\", {x: g.W,", 1), None, None, "M Lucio: esce dal bordo"),
    ("copia del nome letta due volte da chi ascolta la pagina", PAGINA.replace('<div class="wordmark kerf" aria-hidden="true">', '<div class="wordmark kerf">', 1), None, None, "G nome: le copie"),
    ("linea di taglio che resta nascosta se lo script si ferma", PAGINA.replace("animation:cut-anyway 0s 5s forwards", "", 1).replace("@keyframes cut-anyway", "@keyframes cut-mai", 1), None, None, "G nome: la linea di taglio"),
    ("pulsante grande che scarica da qualsiasi indirizzo", PAGINA.replace(f'indexOf("{RILASCI}") === 0', 'indexOf("https://") === 0', 1), None, None, "H download: il pulsante grande"),
    ("pulsante del Mac sparito", PAGINA.replace('id="dl-mac"', 'id="dl-mac2"', 1), None, None, "H download: manca"),
    ("schermata pesante", PAGINA, None, lambda rel: 400_000 if rel == UNA else os.path.getsize(os.path.join(DOCS, rel)), "I peso"),
    ("pagina gonfiata", PAGINA.replace("</body>", "<!--" + "x" * 340_000 + "--></body>", 1), None, None, "I peso: pagina"),
]
for nome, pag, es, ps, atteso in GUASTI:
    trovati = esame(pag, es, ps)
    check(f"X guasto «{nome}»: la prova se ne accorge", (pag != PAGINA or es or ps) and any(atteso in x for x in trovati), trovati[:2])

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
sys.exit(0 if ok == len(results) else 1)
