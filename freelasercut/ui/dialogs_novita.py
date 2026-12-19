# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Aiuto → Novità delle versioni (0.23.12, chiesta da Ale il 5/12/2026).

L'elenco breve di che cosa è cambiato, versione per versione: una riga per voce (titolo e, in piccolo, chi l'ha
segnalata); la spiegazione completa si apre solo se la chiedi. I dati vengono dal CHANGELOG che accompagna il
programma (`freelasercut/novita.py`), letto quando si apre la finestra.

Solo lettura: non tocca laser, movimento, G-code, progetti, profili. Non usa la rete: i collegamenti si aprono solo
con un clic e solo se sono `https`; nessuna immagine viene caricata.
"""
import re

from PySide6.QtCore import QDate, QLocale, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from .. import __version__, i18n, impostazioni, novita
from ..i18n import tr
from ..theme import C, css
from ..updater import REPO
from . import style

PAGINA_VERSIONI = f"https://github.com/{REPO}/releases"
PASSO = 10  # versioni aperte all'inizio (almeno) e aggiunte da «Mostra le precedenti»
TROPPE_NUOVE = 10  # con più versioni nuove di così «Solo le principali» si accende da sola
MAX_RIGHE = 300  # righe mostrate da una ricerca (oltre, si chiede di restringerla)


def apri_https(url):
    """Apre un collegamento solo se è `https`. -> True se l'ha aperto."""
    u = QUrl(str(url))
    if u.scheme().lower() != "https" or not u.host():
        return False
    QDesktopServices.openUrl(u)
    return True


def credito(voce):
    """Il credito nella lingua del programma («segnalato da Evoluzione2»): la formula si traduce, il nome no."""
    if not voce.credito:
        return ""
    frase = {"segnalato da {0}": tr("segnalato da {0}", "{0}"), "chiesto da {0}": tr("chiesto da {0}", "{0}"),
             "rapporto di {0}": tr("rapporto di {0}", "{0}"), "rapporti di {0}": tr("rapporti di {0}", "{0}"),
             "rapporto da {0}": tr("rapporto da {0}", "{0}"), "rapporti da {0}": tr("rapporti da {0}", "{0}"),
             "idea di {0}": tr("idea di {0}", "{0}"), "prova di {0}": tr("prova di {0}", "{0}"),
             "grazie a {0}": tr("grazie a {0}", "{0}"), "traduzione di {0}": tr("traduzione di {0}", "{0}"),
             "contributo di {0}": tr("contributo di {0}", "{0}")}.get(voce.credito[0], voce.credito[0])
    return frase.replace("{0}", voce.credito[1])


def data_in_lettere(data, lingua=None):
    """«2 dicembre 2026», «2 December 2026», «2. Dezember 2026»: mai «2/12/2026», che fuori dall'Italia si legge
    12 febbraio."""
    if data is None:
        return ""
    lingua = lingua or i18n.language()
    loc = QLocale({"it": QLocale.Italian, "en": QLocale.English, "es": QLocale.Spanish, "fr": QLocale.French,
                   "pt": QLocale.Portuguese, "de": QLocale.German, "pl": QLocale.Polish, "ru": QLocale.Russian}.get(lingua, QLocale.English))
    return loc.toString(QDate(data.year, data.month, data.day), "d. MMMM yyyy" if lingua == "de" else "d MMMM yyyy")


def markdown_sicuro(testo):
    """Il testo di una voce per il dettaglio: le immagini diventano il loro testo (niente da caricare, né dalla rete
    né dal disco)."""
    return re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", testo)


class _Riga(QFrame):
    """Una voce: titolo e credito; clic, Invio o Spazio aprono e chiudono la spiegazione completa."""

    def __init__(self, voce, lingua):
        super().__init__()
        self.voce = voce
        self.aperta = False
        self.dettaglio = None
        self.setObjectName("novitaEvidenza" if voce.evidenza else "novitaRiga")
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 4, 8, 4)
        v.setSpacing(4)
        riga = QHBoxLayout()
        riga.setSpacing(6)
        self.freccia = QLabel("▸")
        self.freccia.setObjectName("muted")
        self.freccia.setFixedWidth(12)
        riga.addWidget(self.freccia, 0, Qt.AlignTop)
        if voce.evidenza:  # 0.23.19: la funzione principale della versione, con una stella (non solo un colore)
            stella = QLabel(novita.STELLA)
            stella.setObjectName("novitaStella")
            stella.setToolTip(tr("La novità principale di questa versione"))
            stella.setAccessibleName(tr("La novità principale di questa versione"))
            riga.addWidget(stella, 0, Qt.AlignTop)
        if voce.sicurezza:  # un segno, oltre alla parola «Sicurezza:» nel titolo: non solo un colore
            seg = QLabel()
            seg.setObjectName("novitaSicurezza")
            seg.setPixmap(style.pixmap("alarm", C["warn"], 14))
            seg.setToolTip(tr("Correzione di sicurezza"))
            seg.setAccessibleName(tr("Correzione di sicurezza"))
            riga.addWidget(seg, 0, Qt.AlignTop)
        self.titolo = novita.titolo_in(voce, lingua)
        self.credito = credito(voce)
        html = _html(self.titolo)
        if voce.evidenza:
            html = f"<b>{html}</b>"
        if self.credito:
            html += f' <small style="color:{C["muted"]};">· {_html(self.credito)}</small>'
        self.testo = QLabel(html)
        self.testo.setTextFormat(Qt.RichText)
        self.testo.setWordWrap(True)
        self.testo.setAttribute(Qt.WA_TransparentForMouseEvents)
        riga.addWidget(self.testo, 1)
        v.addLayout(riga)
        self._nome()
        if voce.evidenza:  # la spiegazione si vede subito
            self.apri(True)

    def _nome(self):
        stato = tr("spiegazione aperta") if self.aperta else tr("spiegazione chiusa")
        self.setAccessibleName(" · ".join(x for x in (self.titolo, self.credito, stato) if x))

    def apri(self, si=None):
        self.aperta = (not self.aperta) if si is None else bool(si)
        if self.aperta and self.dettaglio is None:
            d = QLabel()
            d.setObjectName("novitaDettaglio")
            d.setTextFormat(Qt.MarkdownText)
            d.setWordWrap(True)
            d.setOpenExternalLinks(False)
            d.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse
                                      | Qt.LinksAccessibleByKeyboard)
            d.linkActivated.connect(apri_https)
            d.setText(markdown_sicuro(self.voce.testo))
            d.setContentsMargins(18, 0, 0, 4)
            self.layout().addWidget(d)
            self.dettaglio = d
        if self.dettaglio is not None:
            self.dettaglio.setVisible(self.aperta)
        self.freccia.setText("▾" if self.aperta else "▸")
        self._nome()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and (self.dettaglio is None or not self.dettaglio.geometry().contains(
                e.position().toPoint()) or not self.aperta):
            self.apri()
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.apri()
            e.accept()
            return
        super().keyPressEvent(e)


def _velo(colore, alfa=0.12):
    """Il colore «#rrggbb» appena accennato (va bene sul tema chiaro e su quello scuro)."""
    c = str(colore).lstrip("#")
    try:
        r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    except (ValueError, IndexError):
        return "transparent"
    return f"rgba({r}, {g}, {b}, {alfa})"


def _html(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class NovitaDialog(QDialog):
    """La finestra. versioni/motivo: per le prove (altrimenti legge il CHANGELOG del programma)."""

    def __init__(self, parent=None, versioni=None, motivo=None, vista=None, attuale=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Novità delle versioni"))
        self.setMinimumSize(620, 460)
        self.resize(760, 640)
        self.setModal(False)
        self.lingua = i18n.language()
        if versioni is None:
            versioni, motivo = novita.carica()
        self.versioni, self.motivo = list(versioni), motivo or ""
        self.attuale = attuale or novita.numero(__version__)
        self.nuove = {v.numero for v in novita.nuove_per(self.versioni, vista, self.attuale)}
        self.aperte = max(PASSO, len(self.nuove))  # tutte le nuove per te, e almeno dieci
        self.setStyleSheet(css(
            f"QFrame#novitaRiga {{ border: 1px solid transparent; border-radius: 6px; }} "
            f"QFrame#novitaRiga:hover {{ background: {C['panel']}; }} "
            f"QFrame#novitaRiga:focus {{ border: 1px solid {C['accent']}; }} "
            f"QFrame#novitaEvidenza {{ border: 1px solid {C['accent']}; border-left: 4px solid {C['accent']}; "
            f"border-radius: 6px; background: {_velo(C['accent'])}; }} "
            f"QFrame#novitaEvidenza:focus {{ border: 2px solid {C['accent_hi']}; border-left: 4px solid "
            f"{C['accent']}; }} "
            f"QLabel#novitaStella {{ color: {C['accent']}; font-weight: 700; }} "
            f"QLabel#novitaVersione {{ font-weight: 700; }} "
            f"QLabel#novitaNuova {{ color: {C['accent']}; font-weight: 600; }}"))
        v = QVBoxLayout(self)
        alto = QHBoxLayout()
        self.cerca = QLineEdit()
        self.cerca.setPlaceholderText(tr("Cerca nelle novità (una parola, una macchina, un nome)…"))
        self.cerca.setClearButtonEnabled(True)
        self.cerca.setAccessibleName(tr("Cerca nelle novità"))
        self.solo = QCheckBox(tr("Solo le principali"))
        self.solo.setToolTip(tr("Per ogni versione le prime due voci, più le correzioni di sicurezza"))
        self.solo.setChecked(len(self.nuove) > TROPPE_NUOVE)
        alto.addWidget(self.cerca, 1)
        alto.addWidget(self.solo)
        v.addLayout(alto)
        self.nota_lingua = QLabel(tr("I titoli sono tradotti; la spiegazione completa di ogni voce è disponibile in "
                                     "italiano."))
        self.nota_lingua.setObjectName("muted")
        self.nota_lingua.setWordWrap(True)
        self.nota_lingua.setVisible(self.lingua != "it" and bool(self.versioni))
        v.addWidget(self.nota_lingua)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        v.addWidget(self.area, 1)
        basso = QHBoxLayout()
        self.b_altre = QPushButton(tr("Mostra le precedenti"))
        self.b_altre.setAutoDefault(False)
        self.b_altre.clicked.connect(self._altre)
        self.stato = QLabel("")
        self.stato.setObjectName("muted")
        chiudi = QPushButton(tr("Chiudi"))
        chiudi.setAutoDefault(False)
        chiudi.clicked.connect(self.close)
        basso.addWidget(self.b_altre)
        basso.addWidget(self.stato, 1)
        basso.addWidget(chiudi)
        v.addLayout(basso)
        self.cerca.textChanged.connect(self._rifai)
        self.solo.toggled.connect(self._rifai)
        self.righe = []
        self._rifai()

    # ---------------------------------------------------------------- elenco
    def _voci_di(self, versione):
        return novita.principali(versione) if self.solo.isChecked() else list(versione.voci)

    def _rifai(self, *_):
        corpo = QWidget()
        lay = QVBoxLayout(corpo)
        lay.setContentsMargins(4, 4, 10, 4)
        lay.setSpacing(2)
        self.righe = []
        self.intestazioni = []
        parole = self.cerca.text().strip()
        if not self.versioni:
            self._manca(lay)
            mostra, tronca = [], False
        elif parole:  # la ricerca guarda tutte le versioni e tutte le voci, anche con «Solo le principali»
            mostra = novita.cerca(self.versioni, parole, tradotto=lambda voce: novita.titolo_in(voce, self.lingua))
            tronca = False
        else:
            mostra = [(ver, self._voci_di(ver)) for ver in self.versioni[:self.aperte]]
            tronca = False
        n = 0
        for ver, voci in mostra:
            if n >= MAX_RIGHE:
                tronca = True
                break
            testa = QHBoxLayout()
            testa.setContentsMargins(4, 10, 0, 2)
            quando = data_in_lettere(ver.data, self.lingua)
            lab = QLabel(ver.nome + (" · " + quando if quando else ""))
            lab.setObjectName("novitaVersione")
            lab.setFont(style.ui_font(11))  # le grandezze dei caratteri passano da qui: seguono la scelta della persona
            testa.addWidget(lab)
            if ver.numero in self.nuove:  # una scritta, non solo un colore
                nuova = QLabel(tr("nuova per te"))
                nuova.setObjectName("novitaNuova")
                testa.addWidget(nuova)
            testa.addStretch(1)
            lay.addLayout(testa)
            self.intestazioni.append((ver, lab))
            for voce in voci:
                if n >= MAX_RIGHE:
                    tronca = True
                    break
                r = _Riga(voce, self.lingua)
                lay.addWidget(r)
                self.righe.append((ver, r))
                n += 1
            if not parole and len(voci) < len(ver.voci):
                altre = QLabel(tr("… e altre {0} voci", len(ver.voci) - len(voci)))
                altre.setObjectName("muted")
                altre.setContentsMargins(26, 0, 0, 0)
                lay.addWidget(altre)
        if self.versioni and parole and not mostra:
            vuoto = QLabel(tr("Nessun risultato per «{0}».", parole))
            vuoto.setObjectName("novitaVuoto")
            vuoto.setWordWrap(True)
            lay.addWidget(vuoto)
        lay.addStretch(1)
        self.area.setWidget(corpo)
        self.b_altre.setVisible(bool(self.versioni) and not parole and self.aperte < len(self.versioni))
        if not self.versioni:
            self.stato.setText("")
        elif tronca:
            self.stato.setText(tr("Troppi risultati: ne vedi {0}. Aggiungi una parola per restringere.", n))
        elif parole:
            self.stato.setText(tr("{0} voci trovate in {1} versioni", n, len(mostra)))
        else:
            self.stato.setText(tr("{0} versioni su {1}", min(self.aperte, len(self.versioni)), len(self.versioni)))

    def _manca(self, lay):
        """Il CHANGELOG non c'è o non si legge: lo si dice, con il collegamento alla pagina delle versioni."""
        msg = QLabel(tr("In questa copia di FreeLaserCut l'elenco delle novità non è disponibile.\nLo trovi nella "
                        "pagina delle versioni, sul sito del progetto."))
        msg.setObjectName("novitaManca")
        msg.setWordWrap(True)
        lay.addWidget(msg)
        self.b_sito = QPushButton(tr("Apri la pagina delle versioni"))
        self.b_sito.setAutoDefault(False)
        self.b_sito.clicked.connect(lambda: apri_https(PAGINA_VERSIONI))
        riga = QHBoxLayout()
        riga.addWidget(self.b_sito)
        riga.addStretch(1)
        lay.addLayout(riga)

    def _altre(self):
        self.aperte = min(len(self.versioni), self.aperte + PASSO)
        self._rifai()


def apri(win):
    """Apre la finestra (una sola: se c'è già torna davanti) e ricorda che la persona ha avuto le novità fino alla
    versione installata. -> la finestra"""
    dlg = getattr(win, "_novita_dlg", None)
    if dlg is not None:
        try:
            if dlg.isVisible():
                dlg.raise_()
                dlg.activateWindow()
                return dlg
        except RuntimeError:  # finestra già distrutta
            pass
    vista = novita.numero(impostazioni.testo(win.qs, novita.CHIAVE_VISTA, ""))
    dlg = NovitaDialog(win, vista=vista)
    dlg.setAttribute(Qt.WA_DeleteOnClose, False)
    win._novita_dlg = dlg
    if dlg.versioni and dlg.attuale:  # le ha viste: la prossima volta non sono più «nuove per te»
        win.qs.setValue(novita.CHIAVE_VISTA, ".".join(str(x) for x in dlg.attuale))
    dlg.show()
    return dlg
