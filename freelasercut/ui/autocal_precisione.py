# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Autocalibrazione (0.23.19): quanto è precisa la calibrazione, zona per zona, e le ultime misure; e la domanda sullo
spessore del pezzo, quando lo scarto di un lavoro è quello di un pezzo più alto o più basso."""
import json
import math
import os

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QHeaderView, QLabel, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from freelasercut.i18n import tr

from ..core import autocal_lavori as AL
from ..core import autocal_spessore as AS
from ..theme import C
from . import autocal_ui as AU

QUANTE = 12  # misure mostrate
# (fino a mm, colore): la precisione dei nodi del reticolato
FASCE = ((0.5, "#2FA36B"), (1.0, "#8CC152"), (3.0, "#E0A030"))
NON_MISURATA = "#5B6476"


def ultime_misure(quante=QUANTE):
    """Le ultime misure dal registro di questo PC, la più recente per prima. Le righe rovinate si saltano."""
    path = os.path.join(AU._config(), "autocal_lavori.jsonl")
    try:
        with open(path, encoding="utf-8") as fh:
            righe = fh.read().splitlines()[-4 * quante:]
    except OSError:
        return []
    out = []
    for r in righe:
        try:
            d = json.loads(r)
        except ValueError:
            continue
        if isinstance(d, dict):
            out.append(d)
    return out[::-1][:quante]


def testo_misura(d):
    """(data, scarto, esito) di una riga del registro, già tradotti."""
    s = d.get("scarto")
    scarto = "—"
    try:
        if s is not None:
            scarto = tr("{0:.1f} mm", math.hypot(float(s[0]), float(s[1])))
    except (TypeError, ValueError, IndexError):
        pass
    azione = d.get("azione")
    if azione == "entra":
        esito = tr("zona corretta")
    elif azione == "bene":
        esito = tr("andava già bene")
    elif azione == "spessore":
        esito = tr("spessore diverso")
    elif azione in ("decidi", "zero") and d.get("ok"):
        esito = tr("correzione proposta")
    elif d.get("ok"):
        esito = tr("misurato")
    else:
        esito = tr("non misurato") + (": " + tr(str(d["motivo"])) if d.get("motivo") else "")
    q = str(d.get("data") or "")
    if len(q) >= 16 and q[4] == "-" and q[7] == "-":
        q = "%s/%s/%s %s" % (q[8:10], q[5:7], q[0:4], q[11:16])
    return q, scarto, esito


class Mappa(QWidget):
    """Il piano visto dall'alto, con un colore per zona secondo la precisione misurata."""

    def __init__(self, modello):
        super().__init__()
        self.modello = modello
        self.setMinimumSize(300, 240)

    def paintEvent(self, _ev):
        p = QPainter(self)
        bx, by = self.modello.bed
        s = min((self.width() - 2) / bx, (self.height() - 2) / by)
        ox, oy = (self.width() - bx * s) / 2, (self.height() - by * s) / 2
        p.fillRect(QRectF(ox, oy, bx * s, by * s), QColor(NON_MISURATA))
        campo = self.modello.campo
        if campo is not None:
            q, passo = campo["q"], float(campo["passo"])
            p.setClipRect(QRectF(ox, oy, bx * s, by * s))
            for j in range(q.shape[0]):
                for i in range(q.shape[1]):
                    for fino, col in FASCE:
                        if q[j, i] <= fino:
                            p.fillRect(QRectF(ox + (i - 0.5) * passo * s, oy + (by - (j + 0.5) * passo) * s,
                                              passo * s + 1, passo * s + 1), QColor(col))
                            break
            p.setClipping(False)
        p.setPen(QPen(QColor(C["border"]), 1))
        p.drawRect(QRectF(ox, oy, bx * s, by * s))
        p.end()


class PrecisioneDialog(QDialog):
    def __init__(self, win, parent=None):
        super().__init__(parent or win)
        self.setWindowTitle(tr("Precisione della telecamera"))
        self.setMinimumWidth(620)
        lay = QVBoxLayout(self)
        cam = win.camera
        self.mappa = None
        t = QLabel()
        t.setWordWrap(True)
        t.setTextFormat(Qt.RichText)
        lay.addWidget(t)
        if getattr(cam, "model", None) is None:
            t.setText(tr("La telecamera dall'alto non è ancora calibrata."))
        else:
            if cam.model.campo is None:
                t.setText(tr("Nessuna zona misurata dai lavori, per ora: la mappa si colora un lavoro dopo l'altro."))
            else:
                leg = [(FASCE[0][1], tr("entro 0,5 mm")), (FASCE[1][1], tr("entro 1 mm")), (FASCE[2][1], tr("entro 3 mm")),
                       (NON_MISURATA, tr("non ancora misurata"))]
                t.setText("&nbsp;&nbsp; ".join("<span style='color:%s'>■</span> %s" % x for x in leg))
            self.mappa = Mappa(cam.model)
            lay.addWidget(self.mappa, 1)
            h = AU.altezza(cam)
            if h is not None:
                a = QLabel(tr("Telecamera a circa {0:.0f} mm dal piano: con pezzi di spessore diverso la foto si adatta "
                              "da sola.", h))
                a.setWordWrap(True)
                lay.addWidget(a)
        misure = ultime_misure()
        lay.addWidget(QLabel(tr("Ultime misure") if misure else tr("Nessuna misura ancora.")))
        self.tab = QTableWidget(len(misure), 3)
        self.tab.setHorizontalHeaderLabels([tr("Data"), tr("Scarto"), tr("Esito")])
        self.tab.verticalHeader().hide()
        self.tab.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tab.setSelectionMode(QTableWidget.NoSelection)
        self.tab.setWordWrap(True)
        for r, d in enumerate(misure):
            for c, v in enumerate(testo_misura(d)):
                it = QTableWidgetItem(v)
                it.setToolTip(v)
                self.tab.setItem(r, c, it)
        hh = self.tab.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        self.tab.setVisible(bool(misure))
        self.tab.setMaximumHeight(220)
        lay.addWidget(self.tab)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)


# ---------------------------------------------------------------------- «Che spessore stai usando?»
class SpessoreDialog(QDialog):
    """Quanto è alto il pezzo di questo lavoro, e per quale spessore valeva la calibrazione."""

    def __init__(self, parent, mm, ora, ref, chiedi_ref):
        super().__init__(parent)
        self.setWindowTitle(tr("Che spessore stai usando?"))
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        t = QLabel(tr("L'incisione si vede spostata di {0:.1f} mm, come succede con un pezzo più alto o più basso di "
                      "quello della calibrazione. Dimmi gli spessori: non cambio la calibrazione per sbaglio.", mm))
        t.setWordWrap(True)
        lay.addWidget(t)
        f = QFormLayout()
        self.ora = self._casella(ora)
        f.addRow(tr("Il pezzo di questo lavoro:"), self.ora)
        self.ref = self._casella(ref)
        if chiedi_ref:
            f.addRow(tr("Il pezzo della calibrazione:"), self.ref)
        lay.addLayout(f)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(tr("Conferma"))
        bb.button(QDialogButtonBox.Cancel).setText(tr("Non ora"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    @staticmethod
    def _casella(v):
        s = QDoubleSpinBox()
        s.setRange(0.0, 100.0)
        s.setDecimals(1)
        s.setSuffix(" mm")
        s.setValue(float(v))
        return s

    def chiedi(self, fatto):
        """Apre la finestra senza bloccare il programma (può essere già partito un altro lavoro: «Stop» deve
        rispondere) e alla fine chiama fatto((spessore del pezzo, spessore della calibrazione)), o fatto(None) («Non
        ora»)."""
        self.setModal(False)
        self.finished.connect(lambda r: fatto((self.ora.value(), self.ref.value()) if r == QDialog.Accepted else None))
        self.show()


def chiedi_spessore(win, es, stato):
    """Lo scarto somiglia a quello di un pezzo di spessore diverso: si chiede, e la calibrazione della zona non cambia.
    Con due spessori noti si ricava l'altezza della telecamera: da lì in poi la foto si adatta da sola."""
    cam = win.camera
    h, ref = AU.altezza(cam), AU.spessore_ref(cam)
    vecchia = getattr(win, "_spessore_dlg", None)
    if vecchia is not None:  # misura nuova con la domanda di prima ancora aperta: vale quella nuova
        vecchia.blockSignals(True)
        vecchia.close()
        AU.butta_dopo(vecchia)
    dlg = SpessoreDialog(win, math.hypot(*es.scarto), es.spessore, es.spessore if ref is None else ref, h is None)
    win._spessore_dlg = dlg
    impronta = AU._impronta_ora()

    def fatto(risposta):
        win._spessore_dlg = None
        AU.butta_dopo(dlg)
        if risposta is not None and AU._impronta_ora() != impronta:
            # la calibrazione è cambiata mentre la domanda era aperta: la risposta non serve più
            _dici(win, tr("Autocalibrazione: calibrazione lasciata com'era"))
            return
        _spessore_detto(win, es, stato, risposta)

    dlg.chiedi(fatto)


def _spessore_detto(win, es, stato, risposta):
    cam = win.camera
    h = AU.altezza(cam)
    if risposta is None:
        _dici(win, tr("Autocalibrazione: calibrazione lasciata com'era"))
        return
    t, t0 = risposta
    detto, es.spessore = es.spessore, t  # da qui la misura parla di un pezzo alto t
    if abs(AU.spessore_ora(win) - detto) < 1e-6:  # se intanto si è scelto un altro materiale, quello resta
        AU.cambia_spessore(win, t)
    if h is not None:  # l'altezza si sa già: era solo sbagliato lo spessore dichiarato
        if abs(t - detto) < AS.DIVERSO_MM:
            es.spessore = detto
            _stesso_spessore(win, es, stato, t)
            return
        # la proposta era fatta per un pezzo alto «detto»: lo scarto era lo spessore, non c'è niente da usare
        es.spessore, es.ok, es.proposta, es.motivo = detto, False, None, "lo spessore del pezzo era un altro"
        _dici(win, tr("Foto del piano adattata a un pezzo di {0:.1f} mm", t))
        return
    if abs(t - t0) < AS.DIVERSO_MM:
        _stesso_spessore(win, es, stato, t)
        return
    if abs(t - t0) < AS.DIFF_ALTEZZA_MM:
        win._spessore_confermato = float(t)  # per questo spessore non si richiede: i lavori dopo correggono la loro zona
        _dici(win, tr("Autocalibrazione: spessori troppo vicini per regolare la foto, calibrazione lasciata com'era"))
        return
    n = AS.nadir_misurato(es.zone, AU.nadir(cam))
    r = AS.raggiera(es.zone, n)
    nuova = None if r is None or r["spiega"] < 0.7 else AS.altezza_da(r["s"], t0, t, AS.larga_vista(cam.model))
    if nuova is None:
        # gli spessori detti non spiegano lo scarto: niente conti campati in aria, decide la persona
        es.avvisi.append(("gli spessori indicati non spiegano questo scarto: usa la proposta solo se la telecamera si è "
                          "mossa",))
        AU.mostra(win, es, stato)
        return
    from ..camera import camera_file

    extra = {k: v for k, v in (cam.saved or {}).items() if k not in cam.model.to_dict()}
    extra.update({"spessore_ref": float(t0), "altezza_mm": round(nuova, 1), "nadir_mm": [round(v, 1) for v in n]})
    try:
        AL.sostituisci(camera_file(), cam.model, extra)
    except (OSError, ValueError) as exc:
        _dici(win, tr("Non riesco a salvare: {0}", exc))
        return
    AU.ricarica(win)
    _dici(win, tr("Telecamera a circa {0:.0f} mm dal piano: da ora la foto si adatta allo spessore del pezzo (scheda "
                  "Camera)", nuova))


def _stesso_spessore(win, es, stato, t):
    """Non è lo spessore: la telecamera o il pezzo si sono mossi. Decide la persona; per questo spessore non si richiede."""
    win._spessore_confermato = float(t)
    AU.mostra(win, es, stato)


def _dici(win, testo):
    win._autocal_nota = testo
    win.statusBar().showMessage(testo, 12000)
