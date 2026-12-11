# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.16 — Il sito si fa trovare dai motori di ricerca (Ale, 11/12/2026: «scrivendo free laser cut o
freelasercut non mi esce mai la pagina ufficiale»).

Quello che un motore di ricerca legge nella pagina (docs/index.html) e nella mappa del sito (docs/sitemap.xml):
A. titolo e descrizione: il nome per primo, scritto anche staccato («Free Laser Cut»), lunghezze giuste, una volta sola;
B. indirizzo canonico e dati per le anteprime dei link, tutti con lo stesso indirizzo di base;
C. dati strutturati (JSON-LD): si leggono, dicono nome e nomi alternativi, puntano al sito, al codice e al canale
   video; nessun dato personale e nessuna valutazione o recensione (non ne abbiamo: inventarle è vietato);
D. mappa del sito: solo pagine che esistono, senza date (una data sbagliata è peggio di nessuna data);
E. niente che vieti l'indicizzazione; un solo titolo principale con il nome;
X. guasti messi apposta su copie.
R. robots.txt con la riga della mappa; indirizzo canonico uguale al dominio del file CNAME (www.freelasercut.it).
Se il dominio cambia, questa prova dice se è rimasto un indirizzo vecchio da qualche parte.
"""
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


with open(os.path.join(DOCS, "index.html"), encoding="utf-8") as fh:
    PAGINA = fh.read()
with open(os.path.join(DOCS, "sitemap.xml"), encoding="utf-8") as fh:
    MAPPA = fh.read()
with open(os.path.join(DOCS, "robots.txt"), encoding="utf-8") as fh:
    ROBOTS = fh.read()
with open(os.path.join(DOCS, "CNAME"), encoding="utf-8") as fh:
    CNAME = fh.read().strip()

# parole che nel sito pubblico non devono comparire fra i dati per i motori: dati personali di chi sviluppa
PERSONALI = ("felli", "alessandro", "paypal", "@gmail", "avezzano", "simed")
VIETATI_NEI_DATI = ("aggregateRating", "review", "ratingValue", "reviewCount")


def esame(pagina, mappa, docs=DOCS, robots_txt=None, cname=None):
    """-> elenco dei difetti trovati (vuoto = tutto a posto). Usata anche per i guasti voluti."""
    d = []
    testa = pagina[:pagina.index("</head>")] if "</head>" in pagina else pagina
    # ---- A
    titoli = re.findall(r"<title>([^<]*)</title>", testa)
    if len(titoli) != 1:
        d.append("A titolo: deve essercene uno solo")
    titolo = titoli[0] if titoli else ""
    if not titolo.startswith("FreeLaserCut"):
        d.append("A titolo: il nome non è per primo")
    if "Free Laser Cut" not in titolo:
        d.append("A titolo: manca il nome scritto staccato")
    if not 30 <= len(titolo) <= 70:
        d.append(f"A titolo: lunghezza {len(titolo)}")
    descr = re.findall(r'<meta name="description" content="([^"]*)">', testa)
    if len(descr) != 1:
        d.append("A descrizione: deve essercene una sola")
    descr = descr[0] if descr else ""
    if not descr.startswith("FreeLaserCut") or "Free Laser Cut" not in descr:
        d.append("A descrizione: nome o nome staccato mancante")
    if not 70 <= len(descr) <= 160:
        d.append(f"A descrizione: lunghezza {len(descr)}")
    # ---- B
    canon = re.findall(r'<link rel="canonical" href="([^"]*)">', testa)
    if len(canon) != 1:
        d.append("B canonico: deve essercene uno solo")
    base = canon[0] if canon else ""
    if not (base.startswith("https://") and base.endswith("/")):
        d.append("B canonico: deve essere https e finire con /")
    og = dict(re.findall(r'<meta property="og:([a-z_:]+)" content="([^"]*)">', testa))
    if og.get("url") != base:
        d.append("B og:url diverso dal canonico")
    if og.get("site_name") != "FreeLaserCut":
        d.append("B og:site_name")
    if og.get("title") != titolo:
        d.append("B og:title diverso dal titolo")
    img = og.get("image", "")
    if not (base and img.startswith(base) and os.path.isfile(os.path.join(docs, img[len(base):]))):
        d.append("B og:image: non è una figura del sito")
    if 'name="twitter:card"' not in testa:
        d.append("B manca twitter:card")
    # ---- C
    blocchi = re.findall(r'<script type="application/ld\+json">(.*?)</script>', pagina, re.S)
    if len(blocchi) != 1:
        d.append("C dati strutturati: deve esserci un blocco solo")
    nodi = []
    for b in blocchi:
        try:
            j = json.loads(b)
        except ValueError as e:
            d.append(f"C dati strutturati: non si leggono ({e})")
            continue
        if j.get("@context") != "https://schema.org":
            d.append("C dati strutturati: @context")
        nodi += j.get("@graph", [j])
        basso = b.lower()
        for parola in PERSONALI:
            if parola in basso:
                d.append(f"C dati strutturati: dato personale «{parola}»")
        for parola in VIETATI_NEI_DATI:
            if parola.lower() in basso:
                d.append(f"C dati strutturati: «{parola}» (valutazioni che non abbiamo)")
    tipi = {n.get("@type"): n for n in nodi}
    sito = tipi.get("WebSite")
    if not sito:
        d.append("C manca WebSite")
    else:
        if sito.get("name") != "FreeLaserCut" or sito.get("url") != base:
            d.append("C WebSite: nome o indirizzo")
        if "Free Laser Cut" not in (sito.get("alternateName") or []):
            d.append("C WebSite: manca il nome staccato fra i nomi alternativi")
    org = tipi.get("Organization")
    if not org:
        d.append("C manca Organization")
    else:
        if org.get("name") != "FreeLaserCut" or org.get("url") != base:
            d.append("C Organization: nome o indirizzo")
        logo = org.get("logo", "")
        if not (base and logo.startswith(base) and os.path.isfile(os.path.join(docs, logo[len(base):]))):
            d.append("C Organization: il logo non è una figura del sito")
        uguali = org.get("sameAs") or []
        if "https://github.com/fringuello79/FreeLaserCut" not in uguali or not any("youtube.com/@FreeLaserCut" in u
                                                                                   for u in uguali):
            d.append("C Organization: mancano il codice o il canale video")
        for u in uguali:  # solo indirizzi che la pagina mostra già a chi la legge
            if u not in pagina.replace(blocchi[0], ""):
                d.append(f"C Organization: {u} non è fra i collegamenti della pagina")
    if "SoftwareApplication" in tipi:
        d.append("C SoftwareApplication: Google lo vuole con valutazioni o recensioni, che non abbiamo")
    # ---- D
    try:
        radice = ET.fromstring(mappa)
    except ET.ParseError as e:
        d.append(f"D mappa: non si legge ({e})")
        radice = None
    if radice is not None:
        ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
        if radice.tag != ns + "urlset":
            d.append("D mappa: radice")
        locs = [u.findtext(ns + "loc") or "" for u in radice.findall(ns + "url")]
        if not locs or locs[0] != base:
            d.append("D mappa: la prima voce deve essere la pagina principale")
        if len(set(locs)) != len(locs):
            d.append("D mappa: voci doppie")
        for loc in locs:
            if not (base and loc.startswith(base)):
                d.append(f"D mappa: {loc} non è del sito")
                continue
            nome = loc[len(base):]
            if nome and not os.path.isfile(os.path.join(docs, nome)):
                d.append(f"D mappa: {nome} non esiste")
            if nome.startswith("google") or "?" in loc or "#" in loc:
                d.append(f"D mappa: {loc} non va elencato")
        if radice.findall(".//" + ns + "lastmod"):
            d.append("D mappa: niente date (nessuno le terrebbe aggiornate)")
    # ---- R: robots.txt e dominio (il sito è nella radice di www.freelasercut.it)
    robots_txt = ROBOTS if robots_txt is None else robots_txt
    cname = CNAME if cname is None else cname
    if base != f"https://{cname}/":
        d.append(f"R dominio: l'indirizzo canonico non è quello del file CNAME ({cname})")
    righe = [r.strip() for r in robots_txt.splitlines()]
    if f"Sitemap: {base}sitemap.xml" not in righe:
        d.append("R robots.txt: manca la riga Sitemap con l'indirizzo giusto")
    if any(r.lower().replace(" ", "") == "disallow:/" for r in righe):
        d.append("R robots.txt: vieta tutto il sito")
    # ---- E
    if re.search(r'<meta[^>]+name="robots"[^>]+content="[^"]*no(index|follow)', pagina, re.I):
        d.append("E la pagina vieta l'indicizzazione")
    h1 = re.findall(r"<h1[^>]*>(.*?)</h1>", pagina, re.S)
    if len(h1) != 1 or re.sub(r"<[^>]+>", "", h1[0]).strip() != "FreeLaserCut":
        d.append("E titolo principale: uno solo, con il nome")
    corpo = pagina[pagina.index("<body"):] if "<body" in pagina else pagina
    if "Free Laser Cut" not in re.sub(r"<[^>]+>", "", corpo):
        d.append("E il nome staccato non compare nel testo che si legge")
    # tutti gli indirizzi assoluti del nostro sito hanno la stessa base
    for u in set(re.findall(r'https://[a-z0-9.-]+/[^"\s<]*', testa)):
        if "FreeLaserCut" in u and "github.com" not in u and "youtube.com" not in u and base and not u.startswith(base):
            d.append(f"B indirizzo con un'altra base: {u}")
    return d


difetti = esame(PAGINA, MAPPA)
for voce in ("A titolo", "A descrizione", "B canonico", "B og:", "B manca", "B indirizzo", "C dati strutturati",
             "C WebSite", "C manca", "C Organization", "C SoftwareApplication", "D mappa", "R ", "E "):
    suoi = [x for x in difetti if x.startswith(voce)]
    check(f"{voce.strip()}: a posto", not suoi, suoi)
check("nessun difetto in tutto", not difetti, difetti)

# i file che la mappa elenca non sono vietati ai motori e la verifica di Google resta dov'è
check("F il file di verifica di Search Console c'è ancora (se sparisce Google non riconosce più il sito)",
      any(n.startswith("google") and n.endswith(".html") for n in os.listdir(DOCS)))
check("F .nojekyll c'è (GitHub Pages serve i file così come sono, mappa compresa)",
      os.path.isfile(os.path.join(DOCS, ".nojekyll")))

# ------------------------------------------------------------------ X: guasti voluti
BASE = re.findall(r'<link rel="canonical" href="([^"]*)">', PAGINA)[0]
GUASTI = [
    ("titolo senza il nome per primo", PAGINA.replace("<title>FreeLaserCut", "<title>Software: FreeLaserCut", 1), MAPPA, "A titolo"),
    ("canonico tolto", re.sub(r'<link rel="canonical"[^>]*>', "", PAGINA, count=1), MAPPA, "B canonico"),
    ("og:url con un altro indirizzo", PAGINA.replace(f'og:url" content="{BASE}', 'og:url" content="https://example.org/', 1), MAPPA, "B og:url"),
    ("dati strutturati rotti", PAGINA.replace('"@graph": [', '"@graph": [,', 1), MAPPA, "C dati strutturati: non si leggono"),
    ("valutazione inventata", PAGINA.replace('"name": "FreeLaserCut",', '"name": "FreeLaserCut", "aggregateRating": {"ratingValue": 5},', 1), MAPPA, "valutazioni che non abbiamo"),
    ("dato personale nei dati", PAGINA.replace('"sameAs": [', '"sameAs": ["https://paypal.me/x", ', 1), MAPPA, "dato personale"),
    ("mappa con una pagina che non c'è", PAGINA, MAPPA.replace("</urlset>", f"<url><loc>{BASE}manca.html</loc></url></urlset>"), "non esiste"),
    ("mappa con un indirizzo vecchio", PAGINA, MAPPA.replace(BASE, "https://example.org/vecchio/", 1), "D mappa"),
    ("mappa con una data", PAGINA, MAPPA.replace("</loc>", "</loc><lastmod>2026-12-11</lastmod>", 1), "niente date"),
    ("pagina che vieta l'indicizzazione", PAGINA.replace("</head>", '<meta name="robots" content="noindex"></head>', 1), MAPPA, "E la pagina vieta"),
    ("un indirizzo rimasto con la base vecchia dopo un cambio di dominio",
     PAGINA.replace(f'canonical" href="{BASE}', 'canonical" href="https://altro-dominio.example/', 1), MAPPA, "B "),
]
for nome, pag, mp, atteso in GUASTI:
    trovati = esame(pag, mp)
    check(f"X guasto «{nome}»: la prova se ne accorge", pag + mp != PAGINA + MAPPA and any(atteso in x for x in trovati),
          trovati[:2])
for nome, rb, cn, atteso in [
        ("robots.txt che vieta tutto", ROBOTS.replace("Allow: /", "Disallow: /"), None, "vieta tutto"),
        ("robots.txt senza la mappa", ROBOTS.replace("Sitemap:", "# Sitemap:"), None, "manca la riga Sitemap"),
        ("dominio cambiato nel CNAME ma non nella pagina", None, "freelasercut.it", "R dominio")]:
    trovati = esame(PAGINA, MAPPA, robots_txt=rb, cname=cn)
    check(f"X guasto «{nome}»: la prova se ne accorge", any(atteso in x for x in trovati), trovati[:2])

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
sys.exit(0 if ok == len(results) else 1)
