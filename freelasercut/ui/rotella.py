# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.10 (Francesco, segnalazione del 30/11/2026): la rotella del mouse non cambia più per sbaglio i menu a scelta
e le caselle con le frecce.

Scorrendo un pannello lungo (per esempio la scheda Laser) il mouse può fermarsi sopra «Partenza»: la rotella cambiava
la voce senza che la persona se ne accorgesse (da «Coordinate assolute» a «Origine utente»). Le caselle con i numeri
di FreeLaserCut (widgets.NumberField) dalla 0.19 si cambiano con la rotella solo se ci si è cliccato dentro; qui la
stessa regola vale per tutti i QComboBox e le QAbstractSpinBox del programma, finestre comprese:
- senza fuoco (non cliccati): la rotella non li cambia e fa scorrere il pannello o l'elenco che li contiene;
- cliccati (o raggiunti con Tab): la rotella li cambia come prima;
- la rotella non dà più il fuoco da sola (Qt.WheelFocus diventa Qt.StrongFocus).
Gli elenchi aperti (la tendina di un menu a scelta) non cambiano: la rotella li scorre come sempre.
I cursori (QSlider) restano come sono.
"""
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QAbstractScrollArea, QAbstractSpinBox, QApplication, QComboBox, QLineEdit

_TIPI = (QComboBox, QAbstractSpinBox)


def _bersaglio(obj):
    """Il menu a scelta o la casella a cui arriva la rotella: anche quando arriva alla casella di testo che hanno
    dentro (menu a scelta modificabili, caselle con le frecce)."""
    if isinstance(obj, _TIPI):
        return obj
    if isinstance(obj, QLineEdit):
        p = obj.parentWidget()
        if isinstance(p, _TIPI):
            return p
    return None


def _ha_fuoco(w):
    f = QApplication.focusWidget()
    return w.hasFocus() or (f is not None and w.isAncestorOf(f))


def _area(w):
    """Il pannello o l'elenco che contiene w e che scorre (QScrollArea, tabelle, elenchi)."""
    p = w.parentWidget()
    while p is not None:
        if isinstance(p, QAbstractScrollArea) and not isinstance(p, _TIPI):
            return p
        p = p.parentWidget()
    return None


class Rotella(QObject):
    def eventFilter(self, obj, ev):
        try:
            t = ev.type()
        except Exception:  # noqa: BLE001 — con alcune versioni di PySide arrivano oggetti che non sono eventi
            return False
        if t == QEvent.Type.Polish and isinstance(obj, _TIPI):
            if obj.focusPolicy() == Qt.FocusPolicy.WheelFocus:
                obj.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            return False
        if t != QEvent.Type.Wheel:
            return False
        w = _bersaglio(obj)
        if w is None or _ha_fuoco(w):
            return False
        area = _area(w)
        if area is not None and area.isVisible():
            vp = area.viewport()
            pos = w.mapTo(vp, ev.position().toPoint())
            altro = QWheelEvent(pos, ev.globalPosition(), ev.pixelDelta(), ev.angleDelta(), ev.buttons(),
                                ev.modifiers(), ev.phase(), ev.inverted())
            QApplication.sendEvent(vp, altro)
        ev.accept()  # già passata al pannello (o, se non c'è niente da scorrere, semplicemente non usata)
        return True


_FILTRO = []


def installa(app=None):
    """Una volta sola per programma (anche con più finestre). Restituisce il filtro."""
    app = app or QApplication.instance()
    if app is None:
        return None
    if _FILTRO and _FILTRO[0][0] is app:
        return _FILTRO[0][1]
    f = Rotella(app)
    app.installEventFilter(f)
    _FILTRO[:] = [(app, f)]
    return f


def togli():
    """Per le prove (guasto messo apposta): toglie il filtro."""
    if _FILTRO:
        app, f = _FILTRO[0]
        app.removeEventFilter(f)
        _FILTRO.clear()
