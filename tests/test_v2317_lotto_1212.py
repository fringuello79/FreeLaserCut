# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.17 — rapporti del 12/12/2026.

A. Banco: la finestra non si allarga più oltre lo schermo (rapporti FLC-20261211-1314-C769 e -1529-4D6C, schermo
   1366 × 768). La pillola dello stato in alto (macchina, stato, posizione della testa) fissava con il suo testo la
   larghezza minima della finestra: dopo l'homing, più la testa era lontana dall'origine più la finestra si allargava.
   Ora la larghezza minima della finestra non dipende da nessun testo che cambia e resta sotto MAX_MIN px; il testo
   che non ci sta si accorcia (prima la posizione, poi il nome della macchina; lo stato mai) ed è intero nel
   suggerimento. Matrice: 6 lingue × stati × posizioni × nome corto e lunghissimo × progetto lungo × Officina,
   a 1366 e 1024 px.
C. Catalogo: Elegoo Phecda 10W / 20W, AlgoLaser DIY KIT 5W / 10W e BlazeX M3 dalle fonti del produttore (solo elenco, non tolgono
   il riconoscimento ai modelli di prima); «Forse c'è già» trova la CNC 3018 anche scritta come marca (LASER-…-BEEF)
   e le marche scritte staccate («Algo Laser»).
S. Sito: i modelli nuovi nell'elenco della pagina.
F. Guasti messi apposta.
Uso: python tests/test_v2317_lotto_1212.py [banco|classica]
"""
import os
import re
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(TMP, "prova.ini")
os.environ["FLC_UI"] = "classica" if "classica" in sys.argv else "banco"
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtCore import QEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import i18n, laser_request as lr, machines  # noqa: E402

MAX_MIN = 1024  # larghezza minima della finestra del Banco: ci deve stare in uno schermo da 1024 × 768
LINGUE = ("it", "en", "es", "fr", "pt", "de")
NOMI = ("Longer Ray5 Mini", "Una macchina con un nome lunghissimo, scritto da chi l'ha configurata 20W CO2")
POSIZIONI = ([0, 0, 0], [5.1, 3.2, 0], [128.4, 135.0, 0], [399.9, 399.9, 0], [-1234.5, -1234.5, 0])
STATI = ("Idle", "Run", "Hold", "Alarm")


def pump(n=40):
    for _ in range(n):
        app.processEvents()
        app.sendPostedEvents(None, QEvent.DeferredDelete)


def shown(btn):
    """Il testo che si vede davvero sul pulsante (text() dei nostri pulsanti dà quello intero)."""
    return QPushButton.text(btn)


# --------------------------------------------------------------------------------------------- A. Banco
def finestra(lang):
    i18n.set_language(lang)
    from freelasercut.ui import main_window

    main_window.apply_look(app)
    w = main_window.MainWindow()
    w.resize(1366, 768)
    w.show()
    pump()
    return w


def collega(w):
    ctl = w.ctl
    type(ctl).connected = property(lambda s: True)
    ctl.board_silent = lambda: False


def matrice(w, lang, tag=""):
    """Tutte le combinazioni: (larghezze minime viste, larghezze della finestra viste, problemi trovati)."""
    bc = w.banco
    mins, sizes, bad = set(), set(), []
    for nome in NOMI:
        w.profile.name = nome
        for stato in STATI:
            for pos in POSIZIONI:
                st = {"state": stato, "MPos": pos}
                w.ctl.last_status = st
                bc._status(st)
                pump(6)
                mins.add(w.minimumSizeHint().width())
                sizes.add(w.width())
                full, vis = bc.pill.text(), shown(bc.pill)
                if vis != full:
                    if full not in bc.pill.toolTip():
                        bad.append(("suggerimento senza il testo intero", nome[:10], stato, pos))
                    if f"X {pos[0]:.1f}" in vis and nome not in vis:
                        bad.append(("tolto il nome prima della posizione", nome[:10], stato, pos))
    return mins, sizes, bad


if UI == "banco":
    trovate = {}
    for lang in LINGUE:
        w = finestra(lang)
        bc = w.banco
        base = w.minimumSizeHint().width()
        check(f"A1 {lang}: larghezza minima da scollegato ≤ {MAX_MIN} px", base <= MAX_MIN, base)
        collega(w)
        w.editor.doc.name = "Progetto con un nome davvero molto lungo, per vedere se allarga la finestra.flc"
        bc._update_project()
        pump()
        for W in (1366, 1024):
            w.resize(W, 740)
            pump()
            mins, sizes, bad = matrice(w, lang)
            trovate[(lang, W)] = (mins, sizes)
            check(f"A2 {lang} a {W} px: la larghezza minima non cambia mai (stati, posizioni, nomi)", len(mins) == 1,
                  sorted(mins))
            check(f"A3 {lang} a {W} px: la finestra resta larga {W} px in tutte le {len(NOMI) * len(STATI) * len(POSIZIONI)}"
                  " combinazioni", sizes == {W}, sorted(sizes))
            check(f"A4 {lang} a {W} px: minimo ≤ {MAX_MIN} px", max(mins) <= MAX_MIN, max(mins))
            check(f"A5 {lang} a {W} px: testo accorciato con il testo intero nel suggerimento, la posizione se ne va "
                  "prima del nome", not bad, bad[:3])
        # stato sempre intero, anche a 1024 con il nome lunghissimo
        w.resize(1024, 740)
        w.profile.name = NOMI[1]
        from freelasercut.ui.main_window import stato_testo

        ok_stato = []
        for stato in STATI:
            st = {"state": stato, "MPos": [399.9, 399.9, 0]}
            w.ctl.last_status = st
            bc._status(st)
            pump(6)
            ok_stato.append(stato_testo(w.ctl, stato) in shown(bc.pill))
        check(f"A6 {lang}: lo stato della macchina si vede sempre intero, anche col nome lunghissimo a 1024 px",
              all(ok_stato), [shown(bc.pill)])
        check(f"A7 {lang}: text() della pillola dà sempre il testo intero (nome, stato e posizione)",
              NOMI[1] in bc.pill.text() and "X 399.9" in bc.pill.text(), bc.pill.text())
        # progetto lungo
        check(f"A8 {lang}: nome del progetto lungo accorciato, intero nel suggerimento e in text()",
              bc.proj.text().startswith("Progetto con un nome davvero") and bc.proj.toolTip() == bc.proj.text()
              and bc.proj.width() <= bc.proj.MAX_W + 2, (bc.proj.width(), bc.proj.toolTip()[:30]))
        # ricerca: si accorcia senza «…      …»
        s = shown(bc.search)
        check(f"A9 {lang}: la ricerca stretta perde prima «Ctrl+F», poi si accorcia con un solo «…»",
              s.count("…") <= 1 + bc.search.text().count("…") and not re.search(r"…\s+…", s), s)
        # Officina aperta e chiusa
        m0 = w.minimumSizeHint().width()
        bc.toggle_officina()
        pump()
        m1, w1 = w.minimumSizeHint().width(), w.width()
        bc.toggle_officina()
        pump()
        check(f"A10 {lang}: con l'Officina aperta la finestra non si allarga", m1 <= max(m0, MAX_MIN) and w1 == 1024,
              (m0, m1, w1))
        # scollegato: la pillola torna al testo di sempre
        type(w.ctl).connected = property(lambda s: False)
        bc._status({})
        pump()
        check(f"A11 {lang}: scollegato, la pillola dice «Laser non connesso»",
              i18n.tr("○  Laser non connesso") == bc.pill.text(), bc.pill.text())
        if lang == "it":
            # misure della pillola: larghezza desiderata fissa, minimo fisso
            h1 = bc.pill.sizeHint().width()
            bc.pill.set_status("●  ", "A", "Pronta", "   X 1.0  Y 1.0")
            h2 = bc.pill.sizeHint().width()
            bc.pill.set_status("●  ", NOMI[1], "Pronta", "   X -1234.5  Y -1234.5")
            h3 = bc.pill.sizeHint().width()
            check("A12 la larghezza desiderata della pillola è la stessa con qualunque testo (gli altri pulsanti non "
                  "ballano mentre la testa si muove)", h1 == h2 == h3, (h1, h2, h3))
            # F1: guasto — la pillola torna a imporre la larghezza del suo testo
            from freelasercut.ui import banco as bmod

            vecchio_set = bmod._StatusPill.set_status

            def set_rotto(self, *a):  # come la 0.23.16: la pillola larga almeno quanto il suo testo
                vecchio_set(self, *a)
                self.setMinimumWidth(self.fontMetrics().horizontalAdvance(self._full) + self.PAD)

            bmod._StatusPill.set_status = set_rotto
            collega(w)
            w.resize(1366, 740)
            pump()
            mins, sizes, _bad = matrice(w, lang, "guasto")
            bmod._StatusPill.set_status = vecchio_set
            bc.pill.setMinimumWidth(0)
            check("F1 guasto: con la larghezza minima legata al testo, la prova se ne accorge", len(mins) > 1 or
                  len(sizes) > 1, (sorted(mins), sorted(sizes)))
        w.close()
        w.deleteLater()
        pump()
    i18n.set_language("it")

# --------------------------------------------------------------------------------------------- C. Catalogo
ATTESE = {"Elegoo Phecda 10W": ("Elegoo", 400, 400, "10 W", 18000, (0.06, 0.06), "elegoo.com"),
          "Elegoo Phecda 20W": ("Elegoo", 400, 400, "20 W", 18000, (0.07, 0.13), "elegoo.com"),
          "AlgoLaser DIY KIT 5W": ("AlgoLaser", 400, 400, "5 W", 12000, (0.04, 0.09), "algolaser.com"),
          "AlgoLaser DIY KIT 10W": ("AlgoLaser", 400, 400, "10 W", 12000, (0.05, 0.10), "algolaser.com"),
          "BlazeX M3": ("BlazeX", 150, 150, "3–10 W", 20000, (0.08, 0.10), "blazexlaser.com")}
cat = {c[0]: c[1:] for c in machines.CATALOG}
check("C1 i cinque modelli nuovi nel catalogo con marca, area, potenza e velocità delle fonti",
      all(cat.get(n) == v[:5] for n, v in ATTESE.items()), {n: cat.get(n) for n in ATTESE})
check("C2 punto del laser e fonte dichiarati per ognuno",
      all(machines.SPOTS.get(n, (0.08, 0.10)) == v[5] and v[6] in machines.SOURCES.get(n, "") for n, v in ATTESE.items())
      and "BlazeX M3" not in machines.SPOTS)  # BlazeX: punto non dichiarato, resta quello comune
check("C2b BlazeX M3: lato più piccolo per tutti e due, area dichiarata 150 × 200 nella nota",
      machines.AREA_NOTE.get("BlazeX M3") == (150, 200) and cat["BlazeX M3"][1:3] == (150, 150))
check("C3 solo elenco (nessuna scheda vera vista) e presenti nell'elenco dei modelli",
      set(ATTESE) <= machines.SOLO_ELENCO and all(n in machines.catalog_names() for n in ATTESE))
pr = {n: machines.preset_profile(n) for n in ATTESE}
check("C4 profilo pronto: area, velocità su X e Y, punto del laser",
      all((p.bed_x, p.bed_y, p.max_rate_x, p.max_rate_y, p.spot_x_mm, p.spot_y_mm)
          == (v[1], v[2], v[4], v[4], v[5][0], v[5][1]) for (n, v), p in zip(ATTESE.items(), pr.values())),
      {n: (p.bed_x, p.bed_y, p.max_rate_x, p.spot_x_mm, p.spot_y_mm) for n, p in pr.items()})
check("C5 Phecda: si tiene la velocità più bassa dichiarata (Y 18 000, X 25 000 mm/min)",
      pr["Elegoo Phecda 20W"].max_rate_x == 18000 == pr["Elegoo Phecda 20W"].max_rate_y)
check("C6 nomi unici nel catalogo", len(machines.CATALOG) == len({c[0] for c in machines.CATALOG}))


def algo_id():
    return machines.identify(banner=("Grbl 1.1h ['$' for help]",),
                             info=["[VER:1.1h.20230801:ALGOLASER]", "[OPT:VPH,63,512]"],
                             settings={0: "10", 1: "25", 30: "1000", 32: "1", 100: "80", 101: "80", 110: "20000",
                                       111: "20000", 120: "2000", 121: "2000", 130: "400", 131: "400"})


a = algo_id()
check("C7 una scheda AlgoLaser 400 × 400 resta riconosciuta come Alpha 22W, come prima", a.vendor == "AlgoLaser"
      and a.model == "AlgoLaser Alpha 22W", (a.vendor, a.model, a.candidates))
CASI = [(("CNC 3018 PRO", "cnc 3018"), ["Genmitsu CNC 3018-PRO con modulo laser"]),
        (("CNC 3018 PRO", ""), ["Genmitsu CNC 3018-PRO con modulo laser"]),
        (("Genmitsu", "3018"), ["Genmitsu CNC 3018-PRO con modulo laser"]),
        (("Elegoo", "Phecda"), ["Elegoo Phecda 10W", "Elegoo Phecda 20W"]),
        (("Phecda Laser Engraver & Cutter", "ELEGOO"), ["Elegoo Phecda 10W", "Elegoo Phecda 20W"]),
        (("Algo Laser", "DIY KIT 5W"), ["AlgoLaser DIY KIT 5W"]),
        (("ALGO LASER", "DIY KIT"), ["AlgoLaser DIY KIT MK3 15W", "AlgoLaser DIY KIT 5W", "AlgoLaser DIY KIT 10W"]),
        (("Two Trees", "TS2"), ["Two Trees TS2", "Two Trees TS2 20W"]),  # 0.23.19: la 20W ha la sua voce
        # quelli di prima restano uguali
        (("Sculpfun", "S30 Ultra 22W"), ["Sculpfun S30 Ultra 22W"]), (("Longer", "B1 40W"), ["Longer B1 40W"]),
        (("Pinco", "Laser 3000"), []), (("xTool", "S1"), []), (("Sculpfun", "Pro 20W"), []), (("", ""), []),
        (("Sculpfun", ""), []), (("BlazeX", "M3"), ["BlazeX M3"]), (("Pinco Pallo", "40"), []), (("Laser", "20W"), [])]
sbagli = [(a_, lr.known(*a_), att) for a_, att in CASI if lr.known(*a_) != att]
check(f"C8 «Forse c'è già»: {len(CASI)} casi (CNC 3018 scritta come marca, marche staccate, quelli di prima)",
      not sbagli, sbagli)
check("C9 «Forse c'è già» propone al più quattro modelli",
      all(len(lr.known(m, "")) <= 4 for m in ("Atomstack", "Sculpfun", "Longer", "Creality", "Ortur")))

# --------------------------------------------------------------------------------------------- S. Sito
with open(os.path.join(ROOT, "docs", "index.html"), encoding="utf-8") as fh:
    sito = fh.read()
check("S1 il sito elenca Elegoo Phecda, BlazeX M3, AlgoLaser DIY KIT 5W / 10W e la CNC 3018-PRO",
      "<b>Elegoo</b><span>Phecda 10W / 20W</span>" in sito and "<b>BlazeX</b><span>M3</span>" in sito and "DIY KIT 5W / 10W" in sito and "CNC 3018-PRO" in sito)

# --------------------------------------------------------------------------------------------- F. Guasti
vecchio = machines.SOLO_ELENCO
machines.SOLO_ELENCO = frozenset(vecchio - {"AlgoLaser DIY KIT 5W", "AlgoLaser DIY KIT 10W"})
g = algo_id()
machines.SOLO_ELENCO = vecchio
check("F2 guasto: senza «solo elenco» la DIY KIT toglierebbe il riconoscimento alla Alpha 22W, e la prova lo vede",
      g.model != "AlgoLaser Alpha 22W", (g.model, g.candidates))
# 0.23.17 (punto L): «Forse c'è già» ora pesa le parole sul catalogo; il guasto è «ogni parola distingue»
vecchio_rara = lr.RARA
lr.RARA = 1
g2 = lr.known("Sculpfun", "Pro 20W")
lr.RARA = vecchio_rara
check("F3 guasto: se ogni parola contasse come distintiva, «Sculpfun Pro 20W» proporrebbe modelli a caso, e la prova "
      "lo vede", g2 != [] and lr.known("Sculpfun", "Pro 20W") == [], g2)

ok = sum(results)
print(f"\n{ok}/{len(results)} controlli superati [{UI}]")
sys.exit(0 if ok == len(results) else 1)
