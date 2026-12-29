# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Quote sul piano (0.23.0, per tutti dalla 1.0): disegno, doppio clic per il valore, tasto destro per il menu, e quale
distanza nasce dai due clic dello strumento Quota.

Le quote sono solo a schermo: non sono forme, non finiscono nel G-code e non si incidono. Il calcolo è in core/ties.py,
le modifiche passano dall'editor (un passo di Annulla ciascuna).
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF

from ..core import ties
from . import style
from freelasercut.i18n import tr  # noqa: E402

TIE_LINE = "#0CA678"  # verde: diversa dalla selezione (azzurra) e dalla misura (arancio)
TIE_WARN = "#E8590C"  # arancio: chi segue esce dall'area di lavoro o è bloccata e non rispetta la distanza
TIE_OFF = "#868E96"  # grigio: spenta
TIE_HALO = "#1A2233"


def reason_text(why, follower=None, ref=None, axis=""):
    """Perché una quota non si può aggiungere, in parole."""
    name = follower.describe() if follower is not None else ""
    if why == "same":
        return tr("Quota: servono due oggetti diversi")
    if why == "locked":
        return tr("«{0}» è bloccata: non può seguire un altro oggetto (sbloccala, oppure scambia i due)", name)
    if why == "cycle":
        return tr("Quota: «{0}» segue già, anche di seguito, l'altro oggetto (si inseguirebbero)",
                  ref.describe() if ref is not None else "")
    if why == "busy":
        return tr("«{0}» ha già una quota lungo {1}: doppio clic sulla quota per cambiarla, tasto destro per toglierla", name,
                  {"p": tr("X e Y")}.get(axis, axis.upper()))
    return ""


def _pen(color, w, style_=Qt.SolidLine):
    from PySide6.QtGui import QPen

    pen = QPen(QColor(color), w, style_)
    pen.setCapStyle(Qt.RoundCap)
    pen.setCosmetic(True)
    return pen


def items(doc, include_off=True):
    """[(chi segue, indice del legame, legame, riferimento)] da disegnare sul piano attivo."""
    shapes = doc.shapes
    by = {s.id: s for s in shapes}
    act = ties.active(shapes)
    out = []
    for s in shapes:
        on_ids = {id(t) for t in act.get(s.id, ())}
        for k, t in enumerate(getattr(s, "ties", None) or ()):
            ref = by.get(t["ref"])
            if ref is None or ref is s:
                continue  # addormentato: non si disegna
            if id(t) in on_ids or (include_off and t.get("on") is False):
                out.append((s, k, t, ref))
    return out


def label_text(t):
    return f"{t['d']:.2f} mm"


def draw(cv, p, tf):
    """Disegna le quote e ricorda dove sono le etichette (per i clic). Niente se non ce ne sono."""
    cv._tie_hits = []
    if not getattr(cv, "show_ties", True):
        return
    its = items(cv.editor.doc)
    if not its:
        return
    bed = QRectF(0, 0, cv.bed_x, cv.bed_y) if getattr(cv, "bed_x", None) else None
    f1 = style.ui_font(9, style.QFont.Weight.Bold)
    m1 = QFontMetricsF(f1)
    p.save()
    p.setRenderHint(p.RenderHint.Antialiasing, True)
    for s, k, t, ref in its:
        rr, rs = ref.bounds(), s.bounds()
        off = t.get("on") is False
        bad = (not off and (abs(ties.shift(t, rr, rs)[0]) > 1e-4 or abs(ties.shift(t, rr, rs)[1]) > 1e-4)) or \
              (bed is not None and not off and not bed.adjusted(-1e-6, -1e-6, 1e-6, 1e-6).contains(rs))
        col = TIE_OFF if off else TIE_WARN if bad else TIE_LINE
        (x0, y0), (x1, y1) = ties.ends(t, rr, rs)
        va, vb = tf.map(QPointF(x0, y0)), tf.map(QPointF(x1, y1))
        dash = Qt.DashLine if off else Qt.SolidLine
        p.setPen(_pen(TIE_HALO, 3.6))
        p.drawLine(va, vb)
        p.setPen(_pen(col, 1.6, dash))
        p.drawLine(va, vb)
        # segni alle estremità, perpendicolari alla quota
        lx, ly = vb.x() - va.x(), vb.y() - va.y()
        ln = math.hypot(lx, ly)
        nx, ny = (-ly / ln, lx / ln) if ln > 1e-6 else (0.0, 1.0)
        p.setPen(_pen(col, 1.6))
        for v in (va, vb):
            p.drawLine(QPointF(v.x() - nx * 6, v.y() - ny * 6), QPointF(v.x() + nx * 6, v.y() + ny * 6))
        txt = label_text(t)
        w, h = m1.horizontalAdvance(txt) + 26, m1.height() + 4
        box = QRectF(0, 0, w, h)
        mid = (va + vb) / 2
        # sempre di fianco alla linea, mai sopra: non copre i segni né i punti dove si aggancia la Misura
        dist = abs(nx) * (w / 2) + abs(ny) * (h / 2) + 6
        box.moveCenter(QPointF(mid.x() + nx * dist, mid.y() + ny * dist))
        p.setPen(_pen(col, 1.2))
        p.setBrush(QColor(TIE_HALO))
        p.drawRoundedRect(box, 4, 4)
        bianco = "#CED4DA" if off else "#FFFFFF"
        p.drawPixmap(QRectF(box.left() + 5, box.center().y() - 6, 12, 12),
                     style.pixmap("unlock" if off else "lock", bianco, 24), QRectF(0, 0, 24, 24))
        p.setPen(QColor(bianco))
        p.setFont(f1)
        p.drawText(box.adjusted(18, 0, -4, 0), Qt.AlignCenter, txt)
        cv._tie_hits.append((QRectF(box), s.id, k))
    p.restore()


def hit(cv, view_pt):
    """(chi segue, indice) della quota sotto il punto (coordinate della vista), oppure None."""
    for box, sid, k in reversed(getattr(cv, "_tie_hits", None) or ()):
        if box.adjusted(-3, -3, 3, 3).contains(view_pt):
            s = cv.editor.doc.find(sid)
            if s is not None and k < len(s.ties):
                return s, k
    return None


def chiedi_valore(cv, d):
    """La distanza in mm, con quella di adesso già scritta. None = Annulla."""
    from PySide6.QtWidgets import QInputDialog

    v, ok = QInputDialog.getDouble(cv, tr("Quota"), tr("Distanza (mm):"), d, 0.0, ties.D_MAX, 2)
    if not ok:
        return None
    return d if abs(v - d) < 0.005 else v  # valore lasciato com'era: non si arrotonda e niente si sposta


def edit_value(cv, follower, index, value=None):
    """Doppio clic sulla quota: nuova distanza (value per le prove; senza, la chiede). -> True se cambiata."""
    t = follower.ties[index]
    if value is None:
        value = chiedi_valore(cv, t["d"])
        if value is None:
            return False
    cv.editor.set_tie_distance(follower, index, value)
    return True


def menu(cv, follower, index, global_pos, run=True):
    """Menu del tasto destro sulla quota. run=False: lo prepara e lo restituisce senza aprirlo (prove)."""
    from PySide6.QtWidgets import QMenu

    ed = cv.editor
    t = follower.ties[index]
    m = QMenu(cv)
    m.addAction(tr("Cambia la distanza…"), lambda: edit_value(cv, follower, index))
    if t.get("on") is False:
        def on():
            why = ed.set_tie_on(follower, index, True)
            if why:
                ed.message.emit(reason_text(why, follower, ed.doc.find(t["ref"]), t["axis"]))
        m.addAction(tr("Chiudi il lucchetto (tiene la distanza)"), on)
    else:
        m.addAction(tr("Apri il lucchetto (la quota resta, ma non tiene la distanza)"), lambda: ed.set_tie_on(follower, index, False))
    m.addAction(tr("Togli la quota"), lambda: ed.remove_ties([follower], index))
    if run:
        m.exec(global_pos)
    return m


# ------------------------------------------------------------------ dai due clic dello strumento Quota
def anchor_at(rect, x, y, tol):
    """Uno dei 9 punti dell'ingombro vicino a (x, y): [bx, by] oppure None."""
    best, bd = None, tol
    for ex in ties.EDGES:
        for ey in ties.EDGES:
            px, py = ties.point(rect, (ex, ey))
            d = math.hypot(px - x, py - y)
            if d <= bd:
                best, bd = [ex, ey], d
    return best


def oggetto_a(cv, p, tol, escluso=None):
    """La forma di primo livello su cui cade il clic (escluso = id da saltare): prima quella toccata, poi un punto del
    suo ingombro (angolo, metà o centro), infine la più piccola che contiene il punto. None se non c'è niente."""
    doc = cv.editor.doc
    s = cv.hit_shape(p)
    if s is not None and s.id != escluso and s in doc.shapes:
        return s
    off = cv.editor.hidden_layers()
    viste = [x for x in reversed(doc.shapes) if x.id != escluso and not x.hidden and cv.editor.on_shown_layer(x, off)]
    for x in viste:
        if anchor_at(x.bounds(), p.x(), p.y(), tol) is not None:
            return x
    dentro = [x for x in viste if x.bounds().adjusted(-tol, -tol, tol, tol).contains(p)]
    return min(dentro, key=lambda x: x.bounds().width() * x.bounds().height()) if dentro else None


def _lati(rect, p, tol):
    """Che bordi dell'ingombro ha toccato il clic: (x, y), ognuno «min» / «center» / «max» o None; il centro vale solo
    come punto (tutti e due), perché a metà di un lato conta il lato."""
    punto = anchor_at(rect, p.x(), p.y(), tol)
    if punto is not None:
        return punto[0], punto[1], True
    x = "min" if abs(p.x() - rect.left()) <= tol else "max" if abs(p.x() - rect.right()) <= tol else None
    y = "min" if abs(p.y() - rect.top()) <= tol else "max" if abs(p.y() - rect.bottom()) <= tol else None
    return x, y, False


def _verso(lato):
    """Un clic su un lato verticale chiede una quota lungo X, su uno orizzontale lungo Y; angolo, centro e interno no."""
    x, y = lato[0] in ("min", "max"), lato[1] in ("min", "max")
    return "x" if x and not y else "y" if y and not x else ""


def _vuoto(rr, rs, axis):
    (a0, a1), (b0, b1) = ties._span(rr, axis), ties._span(rs, axis)
    return max(b0 - a1, a0 - b1)  # negativo se si sovrappongono


def quota_fra(ref, fol, a, b, tol):
    """Il legame per due clic (a sul riferimento, b su chi segue), con la distanza di adesso. I bordi toccati contano;
    dove il clic non ne tocca nessuno si prendono i due più vicini fra loro, di solito quelli affacciati.
    None se non c'è una distanza da tenere (due punti nello stesso posto)."""
    rr, rs = ref.bounds(), fol.bounds()
    la, lb = _lati(rr, a, tol), _lati(rs, b, tol)
    dx, dy = abs(b.x() - a.x()), abs(b.y() - a.y())
    va, vb = _verso(la), _verso(lb)
    if la[2] and lb[2] and min(dx, dy) <= tol < max(dx, dy):
        axis = "x" if dx > dy else "y"  # due punti sulla stessa riga
    elif (va or vb) and (va == vb or not va or not vb):
        axis = va or vb  # almeno un lato toccato, e l'altro clic non chiede il contrario
    elif la[2] and lb[2] and not va and not vb:
        return ties.make_p(ref.id, rr, rs, list(la[:2]), list(lb[:2]))  # angolo o centro con angolo o centro
    else:
        vx, vy = _vuoto(rr, rs, "x"), _vuoto(rr, rs, "y")
        axis = "x" if vx > vy or (vx == vy and dx >= dy) else "y"
    k = 0 if axis == "x" else 1

    def scelte(lato):
        e = lato[k]
        return (e,) if e in ("min", "max") or (e == "center" and _centro(lato)) else ("min", "max")

    er, es = min(((x, y) for x in scelte(la) for y in scelte(lb)),
                 key=lambda c: abs(ties.edge(rs, axis, c[1]) - ties.edge(rr, axis, c[0])))
    return ties.make_xy(ref.id, rr, rs, axis, er, es)


def _centro(lato):
    return lato[0] == "center" and lato[1] == "center"


def scritta(p, v, testo):
    """Il suggerimento accanto al mouse, su fondo scuro."""
    f = style.ui_font(8)
    m = QFontMetricsF(f)
    w, h = m.horizontalAdvance(testo) + 14, m.height() + 8
    box = QRectF(v.x() + 14, v.y() + 16, w, h)
    vp = QRectF(p.viewport())
    if box.right() > vp.right() - 4:
        box.moveRight(v.x() - 10)
    if box.bottom() > vp.bottom() - 4:
        box.moveBottom(v.y() - 12)
    p.setPen(_pen(TIE_LINE, 1.2))
    p.setBrush(QColor(TIE_HALO))
    p.drawRoundedRect(box, 5, 5)
    p.setPen(QColor("#FFFFFF"))
    p.setFont(f)
    p.drawText(box, Qt.AlignCenter, testo)
