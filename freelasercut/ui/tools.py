# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Strumenti della tela: selezione/trasformazione, nodi, penna, forme, testo, misura, posiziona laser.

Scorciatoie comuni:
  Maiusc  = vincola (proporzioni, quadrato/cerchio, angoli a 15°/45°, asse del trascinamento)
  Ctrl    = dal centro (forme, scala)
  Alt     = disattiva temporaneamente l'aggancio
  Frecce  = sposta di 1 mm (Maiusc 10 mm, Ctrl 0,1 mm)
  Esc     = annulla l'operazione o torna allo strumento Selezione
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QCursor, QPainterPath, QPen, QTransform

from ..core import geom, nodes, ops
from ..core.document import (
    EllipseShape, GroupShape, ImageShape, PathShape, PolygonShape, RectShape, TextShape,
)
from ..theme import C
from . import style
from freelasercut.i18n import tr  # noqa: E402

HANDLE = 4.5  # mezzo lato delle maniglie (px)


def _pen(color, w=1.0, st=Qt.SolidLine):
    p = QPen(QColor(color), w, st)
    p.setCosmetic(True)
    return p


def _mods(e):
    m = e.modifiers()
    return bool(m & Qt.ShiftModifier), bool(m & Qt.ControlModifier), bool(m & Qt.AltModifier)


class Tool:
    name = "tool"
    label = ""

    def __init__(self, cv):
        self.cv = cv
        self.ed = cv.editor

    def activate(self):
        pass

    def deactivate(self):
        pass

    def static_hover(self):
        """True se, muovendo il mouse senza tasti premuti, lo strumento non disegna nulla che lo segua:
        allora il piano ridisegna solo i righelli (più veloce). Di serie no: ridisegno completo."""
        return False

    def cursor(self):
        return QCursor(Qt.CrossCursor)

    def press(self, e, p):
        pass

    def move(self, e, p):
        self._hover_snap(e, p)

    def release(self, e, p):
        pass

    def double_click(self, e, p):
        pass

    def key(self, e):
        if e.key() == Qt.Key_Escape:
            self.cv.set_tool("select")
            return True
        return False

    def draw(self, painter, tf):
        pass

    def wants_key(self, e):
        """True se lo strumento usa questo tasto (ha la precedenza sulle scorciatoie dei menu)."""
        return e.key() in (Qt.Key_Escape,) or (e.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.name != "select")

    def _snap(self, e, p, exclude=frozenset()):
        _, _, alt = _mods(e)
        if alt:
            self.cv.snap_hint = None
            return p
        return self.cv.snap(p, exclude)

    def _hover_snap(self, e, p):
        self._snap(e, p)

    # ---------------------------------------------------------------- 0.23.11: aggancio sul bordo e a squadra
    # (0.23.15: dalla Misura alla base degli strumenti, perché lo usa anche lo strumento Linea)
    PUNTI = ("nodo", "angolo", "centro", "metà")  # gli agganci di sempre, che vincono sul bordo

    def aggancia(self, p, da=None, tieni_griglia=False):
        """Il punto dove va la misura. Prima nodi, angoli, centri e metà (come in tutto il programma); se nessuno è
        vicino e l'aggancio agli oggetti è acceso: il piede a squadra da «da» (mentre si trascina), poi il punto più
        vicino del contorno. Altrimenti guide e griglia, come prima. Richiesta di un utente via Ale, 1/12/2026.
        tieni_griglia (0.23.15, strumento Linea): se il punto di griglia o di guida cade già sul contorno resta quello,
        così chi disegna con la griglia accesa lungo un bordo non perde il passo."""
        q = self.cv.snap(p)
        h = self.cv.snap_hint
        if (h is not None and h[1] in self.PUNTI) or not self.cv.snap_objects:
            return q
        from ..core import lati

        tol = self.cv.px(9)
        paths = self.contorni(p, tol)
        if not paths:
            return q
        if tieni_griglia and h is not None and lati.punto_sul_bordo(paths, q.x(), q.y(), 1e-6) is not None:
            return q
        if da is not None:
            f = lati.piede_a_squadra(paths, da.x(), da.y(), p.x(), p.y(), tol)
            if f is not None:
                r = QPointF(*f)
                self.cv.snap_hint = (r, "a squadra")
                return r
        f = lati.punto_sul_bordo(paths, p.x(), p.y(), tol)
        if f is not None:
            r = QPointF(*f)
            self.cv.snap_hint = (r, "sul bordo")
            return r
        return q

    def contorni(self, p, tol):
        """I contorni delle forme vicine al punto, in coordinate del piano. Le foto non hanno contorni; come per
        l'aggancio ai nodi, si saltano le forme nascoste e quelle con più di 4000 elementi (foto vettorizzate)."""
        out = []
        for s in self.cv.editor.doc.shapes:
            if s.hidden or isinstance(s, ImageShape):
                continue
            if not s.bounds().adjusted(-tol, -tol, tol, tol).contains(p):
                continue
            if isinstance(s, GroupShape):
                for leaf, tf in s.leaves():
                    if isinstance(leaf, ImageShape):
                        continue
                    lp = tf.map(leaf.local_path())
                    if lp.elementCount() <= 4000:
                        out.append(lp)
                continue
            path = s.path()
            if path.elementCount() <= 4000:
                out.append(path)
        return out


# ======================================================================= selezione
class SelectTool(Tool):
    name = "select"
    label = tr("Selezione")

    def __init__(self, cv):
        super().__init__(cv)
        self.mode = None  # None | move | scale | rotate | band
        self.start = None
        self.start_view = None
        self.orig = {}
        self.box = None
        self.handle = None
        self.band = None
        self.moved = False
        self._click_one = None  # 0.18.3: forma di una selezione multipla premuta senza Maiusc/Ctrl (clic = solo lei)

    def cursor(self):
        return QCursor(Qt.ArrowCursor)

    # ---- maniglie in coordinate vista
    def _handles(self, tf):
        b = self.cv.selection_bounds()
        if b.isNull() or (b.width() == 0 and b.height() == 0):
            return {}
        x0, x1 = b.left(), b.right()
        y0, y1 = b.top(), b.bottom()
        xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
        pts = {"bl": (x0, y0), "bm": (xm, y0), "br": (x1, y0), "ml": (x0, ym), "mr": (x1, ym),
               "tl": (x0, y1), "tm": (xm, y1), "tr": (x1, y1)}
        hv = {k: tf.map(QPointF(*v)) for k, v in pts.items()}
        top = hv["tm"]
        hv["rot"] = QPointF(top.x(), top.y() - 26)
        return hv

    def _hit_handle(self, view_pt, tf):
        for k, v in self._handles(tf).items():
            if abs(v.x() - view_pt.x()) <= HANDLE + 3 and abs(v.y() - view_pt.y()) <= HANDLE + 3:
                return k
        return None

    def press(self, e, p):
        if e.button() == Qt.RightButton:
            return
        shift, ctrl, alt = _mods(e)
        tf = self.cv.bed_to_view_tf()
        self.start = p
        self.start_view = e.position()
        self.moved = False
        self._click_one = None
        h = self._hit_handle(e.position(), tf) if self.ed.editable() else None
        if h:
            self.mode = "rotate" if h == "rot" else "scale"
            self.handle = h
            self._grab()
            return
        s = self.cv.hit_shape(p)
        if s is not None:
            if shift or ctrl:
                self.ed.select([s], "toggle")
            elif s not in self.ed.selection:
                self.ed.select([s])
            elif len(self.ed.selection) > 1:
                # 0.18.3: già selezionata insieme ad altre. Se trascini si spostano tutte (come prima); se è solo un
                # clic, al rilascio resta selezionata lei sola. Prima il clic non cambiava niente: dopo un nesting
                # (tutti i pezzi selezionati) sembrava un oggetto unico impossibile da scegliere pezzo per pezzo
                self._click_one = s
            if s in self.ed.selection and self.ed.editable():
                self.mode = "move"
                self._grab()
            else:
                self.mode = None
            return
        self.mode = "band"
        self.band = (e.position(), e.position())
        self._band_mode = "add" if shift else ("toggle" if ctrl else "replace")

    def _grab(self):
        self.orig = {s.id: (s, QTransform(s.tf)) for s in self.ed.editable()}
        self.box = self.ed.selection_bounds()
        self._nodes = None  # i nodi della selezione, per l'aggancio: si leggono al primo movimento

    def _move_nodes(self):
        """I nodi delle forme che si spostano, com'erano alla presa (0.18.11: sono loro ad agganciarsi, insieme
        agli angoli e alle mezzerie dell'ingombro). Troppi nodi, o solo immagini: lista vuota (basta l'ingombro)."""
        if self._nodes is None:
            from ..core import snapping

            pts = []
            for s, tf0 in self.orig.values():
                if isinstance(s, ImageShape):
                    continue
                path = s.path() if s.tf == tf0 else (s.tf.inverted()[0] * tf0).map(s.path())  # sempre com'era alla presa
                n = path.elementCount()
                if len(pts) + n > snapping.MAX_NODES:
                    pts = []
                    break
                for i in range(n):
                    el = path.elementAt(i)
                    if el.type in (QPainterPath.ElementType.MoveToElement, QPainterPath.ElementType.LineToElement):
                        pts.append((el.x, el.y))
                    elif el.type == QPainterPath.ElementType.CurveToElement and i + 2 < n:
                        end = path.elementAt(i + 2)
                        pts.append((end.x, end.y))
            self._nodes = pts
        return self._nodes

    def _apply(self, T):
        for s, tf0 in self.orig.values():
            s.tf = tf0 * T
            s.invalidate()
        self.cv.refresh_live([s for s, _ in self.orig.values()])

    def move(self, e, p):
        shift, ctrl, alt = _mods(e)
        if self.mode is None:
            # cursore informativo sulle maniglie
            tf = self.cv.bed_to_view_tf()
            h = self._hit_handle(e.position(), tf) if self.ed.editable() else None
            cur = {"bl": Qt.SizeBDiagCursor, "tr": Qt.SizeBDiagCursor, "tl": Qt.SizeFDiagCursor, "br": Qt.SizeFDiagCursor,
                   "bm": Qt.SizeVerCursor, "tm": Qt.SizeVerCursor, "ml": Qt.SizeHorCursor, "mr": Qt.SizeHorCursor}.get(h)
            if h == "rot":
                self.cv.viewport().setCursor(Qt.CrossCursor)
            elif cur is not None:
                self.cv.viewport().setCursor(cur)
            elif self.cv.hit_shape(p) is not None:
                self.cv.viewport().setCursor(Qt.SizeAllCursor)
            else:
                self.cv.viewport().setCursor(Qt.ArrowCursor)
            self.cv.snap_hint = None
            return
        if not self.moved:
            if (e.position() - self.start_view).manhattanLength() < 3:
                return
            self.moved = True
            if self.mode in ("move", "scale", "rotate"):
                self.ed.begin({"move": tr("Sposta"), "scale": tr("Scala"), "rotate": tr("Ruota")}[self.mode])
        if self.mode == "band":
            self.band = (self.band[0], e.position())
            return
        if self.mode == "move":
            # 0.18.11: si agganciano gli angoli, le mezzerie, il centro e i nodi della SELEZIONE a quelli delle altre
            # forme (prima si agganciava il punto in cui il mouse aveva preso l'oggetto: l'angolo restava scostato)
            dx, dy = p.x() - self.start.x(), p.y() - self.start.y()
            keep_x = abs(dx) > abs(dy)  # con Maiusc: l'asse su cui ci si sposta
            if shift:  # il vincolo prima dell'aggancio: si cercano i bersagli dove l'oggetto va davvero
                dx, dy = (dx, 0.0) if keep_x else (0.0, dy)
            if alt:
                self.cv.snap_hint = None
            else:
                dx, dy = self.cv.snap_move(self.box, self._move_nodes(), dx, dy, frozenset(self.orig))
            if shift:  # …e dopo: l'aggancio non deve spostare sull'altro asse
                dx, dy = (dx, 0.0) if keep_x else (0.0, dy)
            self._apply(QTransform.fromTranslate(dx, dy))
            self.cv.status.emit(f"Sposta  ΔX {dx:+.2f}  ΔY {dy:+.2f} mm")
            return
        b = self.box
        if self.mode == "rotate":
            c = b.center()
            a0 = math.atan2(self.start.y() - c.y(), self.start.x() - c.x())
            a1 = math.atan2(p.y() - c.y(), p.x() - c.x())
            ang = math.degrees(a1 - a0)
            if shift:
                ang = round(ang / 15.0) * 15.0
            elif ctrl:
                ang = round(ang / 5.0) * 5.0
            r = QTransform()
            r.rotate(ang)
            self._apply(ops.about(r, c.x(), c.y()))
            self.cv.status.emit(f"Ruota  {ang:+.1f}°")
            return
        # scala
        h = self.handle
        x0, x1, y0, y1 = b.left(), b.right(), b.top(), b.bottom()
        ax = x1 if "l" in h[1:] or h in ("tl", "bl", "ml") else x0
        ay = y1 if h.startswith("b") else y0
        if ctrl:
            ax, ay = b.center().x(), b.center().y()
        pt = p if alt else self.cv.snap(p, frozenset(self.orig))
        w0 = max(b.width(), 1e-9)
        h0 = max(b.height(), 1e-9)
        hx = x0 if h in ("tl", "bl", "ml") else x1
        hy = y0 if h.startswith("b") else y1
        sx = (pt.x() - ax) / (hx - ax) if h not in ("tm", "bm") and abs(hx - ax) > 1e-9 else 1.0
        sy = (pt.y() - ay) / (hy - ay) if h not in ("ml", "mr") and abs(hy - ay) > 1e-9 else 1.0
        corner = h in ("tl", "tr", "bl", "br")
        if corner and not shift:  # angoli: proporzioni bloccate (Maiusc per sbloccarle)
            k = max(abs(sx), abs(sy))
            sx = math.copysign(k, sx) if sx else k
            sy = math.copysign(k, sy) if sy else k
        if abs(sx) < 1e-4:
            sx = 1e-4
        if abs(sy) < 1e-4:
            sy = 1e-4
        self._apply(ops.about(QTransform.fromScale(sx, sy), ax, ay))
        self.cv.status.emit(f"Scala  L {w0 * abs(sx):.2f}  A {h0 * abs(sy):.2f} mm  ({abs(sx) * 100:.1f}% × {abs(sy) * 100:.1f}%)")

    def release(self, e, p):
        if self.mode == "band" and self.band is not None:
            a, b = self.band
            if (b - a).manhattanLength() > 3:
                pa, pb = self.cv.to_bed(a), self.cv.to_bed(b)
                r = QRectF(pa, pb).normalized()
                crossing = b.x() < a.x()  # da destra a sinistra: anche ciò che tocca
                shapes = self.cv.shapes_in_rect(r, crossing)
                self.ed.select(shapes, self._band_mode)
            elif self._band_mode == "replace":
                self.ed.clear_selection()
            self.band = None
        elif self.mode in ("move", "scale", "rotate") and self.moved:
            self.ed.commit()
        one, self._click_one = self._click_one, None
        if one is not None and not self.moved and one in self.ed.selection and len(self.ed.selection) > 1:
            self.ed.select([one])
        self.mode = None
        self.cv.snap_hint = None

    def double_click(self, e, p):
        s = self.cv.hit_shape(p)
        if s is None:
            s = self.cv.clipped_photo_at(p)  # 0.23.17: in mezzo a una foto ritagliata (di un gruppo si prendono i bordi)
        if isinstance(s, TextShape):
            self.cv.edit_text.emit(s)
        elif isinstance(s, (ImageShape, GroupShape)):
            if e is None or e.button() == Qt.LeftButton:
                self.cv.edit_photo.emit(s)  # 0.23.17 (Ale): doppio clic sulla foto = «Prepara foto»
        elif s is not None:
            self.ed.select([s])
            self.cv.set_tool("nodes")

    def key(self, e):
        k = e.key()
        shift, ctrl, _ = _mods(e)
        if k == Qt.Key_Escape:
            if self.mode in ("move", "scale", "rotate") and self.moved:
                self.ed.cancel()
                self.mode = None
            else:
                self.ed.clear_selection()
            return True
        if k in (Qt.Key_Delete, Qt.Key_Backspace):
            self.ed.delete()
            return True
        steps = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, 1), Qt.Key_Down: (0, -1)}
        if k in steps and not self.ed.selection:
            if not e.isAutoRepeat():
                self.cv.jog_requested.emit(*steps[k])  # nessuna selezione: le frecce muovono la testa
            return True
        if k in steps and self.ed.editable():
            d = 10.0 if shift else (0.1 if ctrl else 1.0)
            dx, dy = steps[k]
            self.ed.transform(QTransform.fromTranslate(dx * d, dy * d), tr("Sposta"))
            return True
        return False

    def static_hover(self):
        return self.mode is None  # passando col mouse cambia solo il cursore: nulla da ridisegnare sul piano

    def draw(self, p, tf):
        hv = self._handles(tf)
        if hv and self.mode != "band":
            b0, b1 = hv["bl"], hv["tr"]
            p.setPen(_pen(C["accent"], 1, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(b0, b1).normalized())
            if self.ed.editable():
                p.setPen(_pen(C["accent_hi"], 1))
                p.drawLine(hv["tm"], hv["rot"])
                for k, v in hv.items():
                    if k == "rot":
                        p.setBrush(QColor(C["panel"]))
                        p.drawEllipse(v, HANDLE + 1, HANDLE + 1)
                    else:
                        p.setBrush(QColor("#FFFFFF"))
                        p.drawRect(QRectF(v.x() - HANDLE, v.y() - HANDLE, 2 * HANDLE, 2 * HANDLE))
        if self.mode == "band" and self.band is not None:
            a, b = self.band
            crossing = b.x() < a.x()
            col = QColor(C["success"] if crossing else C["accent"])
            fill = QColor(col)
            fill.setAlpha(30)
            p.setPen(_pen(col.name(), 1, Qt.DashLine if crossing else Qt.SolidLine))
            p.setBrush(fill)
            p.drawRect(QRectF(a, b).normalized())


# ======================================================================= nodi
class _NodeItem:
    """Una forma che si sta modificando a nodi: la forma e i suoi sottopercorsi (coordinate del piano)."""
    __slots__ = ("shape", "subs", "began", "broken")

    def __init__(self, shape):
        self.shape = shape
        self.subs = nodes.from_path(shape.path())
        self.began = False  # già trasformata in tracciato in questo passo di modifica
        self.broken = False  # 0.22.6: «Spezza» ha aperto un percorso chiuso: rileggendolo resta aperto (_keep_open)


def _keep_open(edited, reread):
    """0.22.6 (rapporto FLC-20261123-1822-0573, «non taglia»): rileggendo il tracciato, un percorso che finisce dove
    comincia torna «chiuso». Così «Spezza» (B) su una forma chiusa veniva annullato appena fatto. Qui un percorso che la
    modifica ha lasciato aperto resta aperto (stessi punti, ultimo nodo sopra il primo); la geometria non cambia."""
    if len(edited) != len(reread):
        return reread
    out = []
    for a, b in zip(edited, reread):
        if (not a.closed and b.closed and len(a.nodes) == len(b.nodes) + 1
                and all(math.dist(x.pt(), y.pt()) < 1e-4 for x, y in zip(a.nodes, b.nodes))):
            b = nodes.SubPath([n.copy() for n in a.nodes], False)
        out.append(b)
    return out


def _keep_corners(edited, reread):
    """0.23.18: rileggendo il tracciato, un nodo con le maniglie in linea torna «morbido»: così «Nodo ad angolo» (C) su
    un nodo morbido non faceva niente, e le sue maniglie continuavano a muoversi insieme. Qui un nodo che la modifica ha
    lasciato ad angolo resta ad angolo finché si resta nello strumento (stessi nodi negli stessi punti); la geometria
    non cambia. Nel progetto si salva solo il tracciato: appena si sposta una maniglia lo spigolo è nel disegno."""
    if len(edited) != len(reread):
        return reread
    for a, b in zip(edited, reread):
        if a.closed != b.closed or len(a.nodes) != len(b.nodes):
            continue
        if not all(math.dist(x.pt(), y.pt()) < 1e-6 for x, y in zip(a.nodes, b.nodes)):
            continue
        for x, y in zip(a.nodes, b.nodes):
            if y.smooth and not x.smooth:
                y.smooth = False
    return reread


class NodeTool(Tool):
    """Modifica nodi. 0.19.5: i nodi di tutte le forme selezionate, più nodi selezionati insieme (Ctrl/Maiusc+clic,
    rettangolo sul vuoto, Ctrl+A), spostamento/elimina/tipo su tutti, unione di due estremi (J fonde, Maiusc+J
    collega). Riferimento di un nodo: (k, si, ni) = forma k di self.items, sottopercorso si, nodo ni.
    `target`, `subs` e `sel_node` restano come prima e si riferiscono alla forma del nodo principale."""
    name = "nodes"
    label = tr("Modifica nodi")

    def __init__(self, cv):
        super().__init__(cv)
        self.items = []
        self.cur = 0  # forma del nodo principale (quella di target/subs)
        self.sel = []  # nodi selezionati, in ordine; l'ultimo è il principale
        self.drag = None  # (tipo, k, si, ni) tipo: node | in | out | seg ; per seg ni = (i, j, t)
        self.hover = None  # (tipo, k, si, ni)
        self.hover_seg = None  # (k, si, i, j, t, q)
        self.band = None  # (inizio, fine) in coordinate vista: rettangolo per scegliere i nodi
        self._band_add = False
        self._last = None
        self._txn = False  # passo di modifica aperto (begin)
        self._ctx = None  # 0.22.6: (punto, nodo, tratto) dell'ultimo clic destro, per il comando scelto dal menu

    # ---- compatibilità: la forma e il nodo «principali»
    @property
    def target(self):
        return self.items[self.cur].shape if 0 <= self.cur < len(self.items) else None

    @property
    def subs(self):
        return self.items[self.cur].subs if 0 <= self.cur < len(self.items) else []

    @property
    def sel_node(self):
        if self.sel and self.sel[-1][0] == self.cur:
            return self.sel[-1][1:]
        return None

    @sel_node.setter
    def sel_node(self, v):
        self.sel = [] if v is None else [(self.cur,) + tuple(v)]

    @property
    def began(self):
        return self._txn

    def cursor(self):
        return QCursor(Qt.ArrowCursor)

    def activate(self):
        self._load()

    def deactivate(self):
        self.items = []
        self.sel = []
        self.band = None
        self._tell()

    # ---- 0.25.0 (Evoluzione2): posizione dei nodi scelti, con le frecce e dalle caselle X e Y
    _told = None

    def _tell(self):
        """Avvisa la barra quando cambiano i nodi scelti o la loro posizione."""
        b = self.node_bounds()
        now = None if b is None else (len(self.sel), b.x(), b.y(), b.width(), b.height())
        if now != self._told:
            self._told = now
            self.cv.nodes_changed.emit()

    def _fresh(self):
        """0.25.2 (rapporto 804A): dopo Annulla/Ripeti le forme del documento sono oggetti nuovi; i nodi si ricaricano
        da quelle, tenendo la scelta. Prima restavano disegnati e scelti i nodi di prima dell'Annulla, e le frecce non
        muovevano più niente finché non si deselezionava tutto. Mai a metà di un trascinamento o di un passo aperto."""
        if self.items and self.drag is None and not self._txn and self._stale():
            self._load(keep=True)

    def chosen(self):
        """I nodi scelti ancora validi, ognuno una volta."""
        self._fresh()
        if self._stale():
            return []
        return list(dict.fromkeys(tuple(r) for r in self.sel if self._valid(r)))

    def node_bounds(self):
        """Ingombro dei nodi scelti, in mm sul piano (solo i nodi, non le maniglie); None se non ce n'è."""
        pts = [self._node(r).pt() for r in self.chosen()]
        if not pts:
            return None
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return QRectF(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))

    def shift_nodes(self, dx, dy, again=False):
        """Sposta i nodi scelti (e le loro maniglie), in mm sul piano. again: freccia tenuta premuta, resta un solo passo
        di Annulla. -> True se si è spostato qualcosa."""
        refs = self.chosen()
        banco = getattr(self.cv.window(), "banco", None)
        if banco is not None and banco.locked():  # Banco: durante l'incisione il piano in lavoro non si tocca
            return False
        if not refs or self._txn or self.drag is not None or not (math.isfinite(dx) and math.isfinite(dy)) or (dx == dy == 0):
            return False
        label = tr("Sposta i nodi")
        self._ensure_path([r[0] for r in refs], label)
        for r in refs:
            self._node(r).move(dx, dy)
        self._push([r[0] for r in refs])
        self._finish()
        if again:
            self.ed.merge_last(label)
        self._tell()
        return True

    def _load(self, keep=False):
        old_sel = [(self.items[k].shape.id, si, ni) for k, si, ni in self.sel] if keep else []
        shapes = [s for s in self.ed.editable() if not isinstance(s, (ImageShape, GroupShape))]
        self.items = [_NodeItem(s) for s in shapes]
        self.cur = 0
        by_id = {it.shape.id: k for k, it in enumerate(self.items)}
        self.sel = [(by_id[i], si, ni) for i, si, ni in old_sel if i in by_id and self._valid((by_id[i], si, ni))]
        if self.sel:
            self.cur = self.sel[-1][0]
        self.hover = self.hover_seg = None
        self._ctx = None

    def _valid(self, ref):
        k, si, ni = ref
        return 0 <= k < len(self.items) and 0 <= si < len(self.items[k].subs) and 0 <= ni < len(self.items[k].subs[si].nodes)

    def _stale(self):
        shapes = self.ed.doc.shapes
        return not self.items or any(it.shape not in shapes for it in self.items)

    def _node(self, ref):
        k, si, ni = ref
        return self.items[k].subs[si].nodes[ni]

    # ---- passo di modifica (un solo Annulla per azione)
    def _ensure_path(self, ks=None, label=None):
        """Prima modifica: le forme toccate diventano tracciati (in automatico, annullabile)."""
        if not self._txn:
            self.ed.begin(label or tr("Modifica nodi"))
            self._txn = True
        for k in (range(len(self.items)) if ks is None else sorted(set(ks))):
            it = self.items[k]
            if it.began:
                continue
            it.began = True
            s = it.shape
            if not isinstance(s, PathShape) or not s.tf.isIdentity():
                new = PathShape(nodes.to_path(it.subs), layer=s.layer)
                new.id = s.id
                idx = self.ed.doc.shapes.index(s)
                self.ed.doc.shapes[idx] = new
                self.ed.selection = [new if x is s else x for x in self.ed.selection]
                it.shape = new

    def _push(self, ks=None):
        for k in (range(len(self.items)) if ks is None else sorted(set(ks))):
            it = self.items[k]
            if it.began:
                it.shape.set_path(nodes.to_path(it.subs))
        self.ed.preview_changed()

    def _finish(self):
        if self._txn:
            self.ed.commit()
            self._txn = False
            for it in self.items:
                it.began = False
                reread = nodes.from_path(it.shape.path())
                it.subs = _keep_corners(it.subs, _keep_open(it.subs, reread) if it.broken else reread)
            self.sel = [r for r in self.sel if self._valid(r)]

    # ---- ricerca sotto il mouse
    def _hit(self, view_pt, tf):
        best = None
        single = self.sel[-1] if len(self.sel) == 1 else None
        for k, it in enumerate(self.items):
            for si, sp in enumerate(it.subs):
                for ni, nd in enumerate(sp.nodes):
                    for kind, pt in (("in", nd.cin), ("out", nd.cout), ("node", nd.pt())):
                        if pt is None:
                            continue
                        if kind != "node" and single != (k, si, ni):
                            continue
                        v = tf.map(QPointF(*pt))
                        d = math.hypot(v.x() - view_pt.x(), v.y() - view_pt.y())
                        if d <= 7 and (best is None or d < best[0] or kind == "node" and best[1] != "node" and d <= best[0] + 1):
                            best = (d, kind, k, si, ni)
        return best[1:] if best else None

    def _hit_seg(self, p):
        best = None
        tol = self.cv.px(6)
        for k, it in enumerate(self.items):
            for si, sp in enumerate(it.subs):
                for i, j in sp.segments():
                    t, d, q = nodes.nearest_on_segment(sp, i, j, (p.x(), p.y()))
                    if d <= tol and (best is None or d < best[0]):
                        best = (d, k, si, i, j, t, q)
        return best[1:] if best else None

    # ---- mouse
    def press(self, e, p):
        if e.button() != Qt.LeftButton:
            return
        self._ctx = None
        shift, ctrl, _ = _mods(e)
        add = shift or ctrl
        tf = self.cv.bed_to_view_tf()
        if self._stale():
            self._load(keep=True)
        h = self._hit(e.position(), tf) if self.items else None
        if h:
            kind, k, si, ni = h
            ref = (k, si, ni)
            if kind == "node":
                if add:  # Ctrl/Maiusc+clic: aggiunge o toglie il nodo
                    if ref in self.sel:
                        self.sel.remove(ref)
                        if self.sel:
                            self.cur = self.sel[-1][0]
                        self.drag = None
                        return
                    self.sel.append(ref)
                elif ref not in self.sel:
                    self.sel = [ref]
                else:  # già selezionato: diventa il principale, si trascinano tutti
                    self.sel.remove(ref)
                    self.sel.append(ref)
                self.cur = k
            self.drag = (kind, k, si, ni)
            self._last = p
            return
        seg = self._hit_seg(p) if self.items else None
        if seg:
            k, si, i, j, t, q = seg
            self.cur = k
            self.drag = ("seg", k, si, (i, j, t))
            self._last = p
            return
        s = self.cv.hit_shape(p)
        if s is not None and not isinstance(s, (ImageShape, GroupShape)):
            if add:  # aggiunge la forma a quelle che si modificano, i nodi scelti restano
                self.ed.select([s], "add")
                self._load(keep=True)
            else:
                self.ed.select([s])
                self._load()
            return
        # vuoto: rettangolo per scegliere i nodi (senza movimento = deseleziona)
        self.band = (e.position(), e.position())
        self._band_add = add

    def move(self, e, p):
        shift, ctrl, alt = _mods(e)
        if self.band is not None:
            self.band = (self.band[0], e.position())
            return
        if self.drag is None:
            if self._ctx is not None and (e.position() - self._ctx[0]).manhattanLength() > 240:
                self._ctx = None  # il mouse è andato altrove: il clic destro di prima non vale più
            tf = self.cv.bed_to_view_tf()
            self.hover = self._hit(e.position(), tf) if self.items else None
            self.hover_seg = None if self.hover else (self._hit_seg(p) if self.items else None)
            self.cv.snap_hint = None
            return
        kind, k, si, ni = self.drag
        if kind == "node":
            refs = list(self.sel) if (k, si, ni) in self.sel else [(k, si, ni)]
            self._ensure_path([r[0] for r in refs])
            nd = self._node((k, si, ni))
            q = p if alt else self.cv.snap(p, frozenset(self.items[r[0]].shape.id for r in refs))
            if shift:  # vincola orizzontale/verticale rispetto al punto di partenza
                if abs(q.x() - self._last.x()) > abs(q.y() - self._last.y()):
                    q = QPointF(q.x(), nd.y)
                else:
                    q = QPointF(nd.x, q.y())
            dx, dy = q.x() - nd.x, q.y() - nd.y
            for r in refs:
                self._node(r).move(dx, dy)
            self._last = p
            self._push([r[0] for r in refs])
            return
        self._ensure_path([k])
        sp = self.items[k].subs[si]
        if kind in ("in", "out"):
            nodes.move_handle(sp.nodes[ni], kind, p.x(), p.y())
        elif kind == "seg":
            i, j, t = ni
            if not sp.is_curve(i, j):
                nodes.curve_segment(sp, i, j)
            dx, dy = p.x() - self._last.x(), p.y() - self._last.y()
            # piega il segmento: le maniglie si spostano pesate sulla posizione afferrata
            wa = (1 - t) * 1.5
            wb = t * 1.5
            a, b = sp.nodes[i], sp.nodes[j]
            a.cout = (a.cout[0] + dx * wa, a.cout[1] + dy * wa)
            b.cin = (b.cin[0] + dx * wb, b.cin[1] + dy * wb)
            a.smooth = b.smooth = False
        self._last = p
        self._push([k])

    def release(self, e, p):
        if self.band is not None:
            a, b = self.band
            self.band = None
            r = QRectF(a, b).normalized()
            if r.width() < 3 and r.height() < 3:
                if not self._band_add:
                    self.sel = []
                return
            tf = self.cv.bed_to_view_tf()
            got = [(k, si, ni) for k, it in enumerate(self.items) for si, sp in enumerate(it.subs)
                   for ni, nd in enumerate(sp.nodes) if r.contains(tf.map(QPointF(*nd.pt())))]
            if self._band_add:
                self.sel += [g for g in got if g not in self.sel]
            else:
                self.sel = got
            if self.sel:
                self.cur = self.sel[-1][0]
            return
        joined = False
        if self.drag and self.drag[0] == "node" and self._txn and len(self.sel) <= 1:
            # rilascio di un estremo aperto su un altro estremo della stessa forma: unisce (come prima)
            k = self.drag[1]
            subs = self.items[k].subs
            before = (len(subs), sum(1 for sp in subs if sp.closed))
            nodes.join_endpoints(subs, self.cv.px(6))
            self._push([k])
            if before == (len(subs), sum(1 for sp in subs if sp.closed)):
                # 0.20.6: …o su un estremo di un'altra linea: le due linee diventano una sola
                joined = self._join_other_shape(*self.drag[1:])
        self.drag = None
        self._finish()
        if joined:
            self.ed.selection_changed.emit()
            self.cv.status.emit(tr("Linee unite: ora sono una linea sola"))

    def _join_other_shape(self, k, si, ni):
        """0.20.6 (rapporto FLC-20261117-1900-E1C9: «unendo due estremità mi aspettavo un'unione, invece risultano
        sempre due linee separate»): l'estremo aperto appena trascinato è stato lasciato sopra un estremo aperto di
        un'altra forma (selezionata o no, non bloccata, non nascosta): il nodo va esattamente lì e le due forme
        diventano una, sul livello di quella che si stava modificando. Dentro il passo di modifica già aperto.
        -> True se ha unito."""
        it = self.items[k]
        if not nodes.is_open_end(it.subs, si, ni):
            return False
        nd = it.subs[si].nodes[ni]
        px, py = nd.pt()
        tol = self.cv.px(6)
        doc = self.ed.doc
        best = None
        for s in doc.shapes:
            if s is it.shape or s.locked or s.hidden or isinstance(s, (ImageShape, GroupShape)):
                continue
            cs = doc.layers.get(s.layer)
            if cs is not None and not cs.show:
                continue
            if not s.bounds().adjusted(-tol, -tol, tol, tol).contains(QPointF(px, py)):
                continue
            kk = next((n for n, x in enumerate(self.items) if x.shape is s), None)
            subs = self.items[kk].subs if kk is not None else nodes.from_path(s.path())
            for sp in subs:
                if sp.closed or len(sp.nodes) < 2:
                    continue
                for end in (sp.nodes[0], sp.nodes[-1]):
                    d = math.dist((px, py), end.pt())
                    if d <= tol and (best is None or d < best[0]):
                        best = (d, s, kk, end.pt())
        if best is None:
            return False
        _d, other, kk, q = best
        nd.move(q[0] - px, q[1] - py)
        if kk is None:
            self.items.append(_NodeItem(other))
            kk = len(self.items) - 1
        self._ensure_path([k, kk])
        ia, ib = self.items[k], self.items[kk]
        ia.subs.extend(ib.subs)
        nodes.join_endpoints(ia.subs, 1e-6)
        gone = ib.shape
        doc.shapes.remove(gone)
        self.ed.selection = [x for x in self.ed.selection if x is not gone]
        self.items.pop(kk)
        k = k if k < kk else k - 1
        self.cur = k
        self.sel = []
        self._push([k])
        return True

    def double_click(self, e, p):
        seg = self._hit_seg(p) if self.items else None
        if seg:
            k, si, i, j, t, q = seg
            self.cur = k
            self._ensure_path([k])
            n = nodes.insert_node(self.items[k].subs[si], i, j, t)
            self.sel = [(k, si, n)]
            self._push([k])
            self._finish()

    # ---- tastiera
    _KEYS = (Qt.Key_D, Qt.Key_C, Qt.Key_S, Qt.Key_B, Qt.Key_I, Qt.Key_M, Qt.Key_L, Qt.Key_A, Qt.Key_J, Qt.Key_Delete,
             Qt.Key_Backspace, Qt.Key_Escape)

    def wants_key(self, e):
        m = e.modifiers()
        if e.key() == Qt.Key_A and (m & Qt.ControlModifier) and not (m & (Qt.AltModifier | Qt.ShiftModifier)):
            return bool(self.items)  # Ctrl+A: tutti i nodi (invece di «seleziona tutto» del menu)
        if e.key() in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down) and not (m & Qt.AltModifier):
            return bool(self.sel)
        return e.key() in self._KEYS and not (m & (Qt.ControlModifier | Qt.AltModifier))

    def _op(self, fn, ks=None):
        self._ensure_path(ks)
        fn()
        self._push(ks)
        self._finish()
        return True

    def _targets(self):
        """Nodi su cui agire: quello sotto il mouse se non è fra i selezionati, altrimenti tutti i selezionati."""
        if self.hover and self.hover[0] == "node":
            ref = self.hover[1:]
            if ref not in self.sel:
                return [ref]
        return [r for r in self.sel if self._valid(r)]

    def select_all_nodes(self):
        self.sel = [(k, si, ni) for k, it in enumerate(self.items) for si, sp in enumerate(it.subs)
                    for ni in range(len(sp.nodes))]
        if self.sel:
            self.cur = self.sel[-1][0]
        self.cv.viewport().update()

    def delete_nodes(self, refs):
        refs = sorted(set(refs), key=lambda r: (r[0], -r[1], -r[2]))
        self.sel = []

        def do():
            for k, si, ni in refs:
                subs = self.items[k].subs
                if si < len(subs) and ni < len(subs[si].nodes):
                    nodes.delete_node(subs, si, ni)
        return self._op(do, [r[0] for r in refs])

    # ---- menu del tasto destro (0.22.6, rapporto FLC-20261123-1822-0573: i comandi dei nodi c'erano solo da tastiera)
    def context_target(self, view_pt):
        """Tasto destro: il nodo sotto il mouse diventa quello scelto (se non lo era già); senza nodo, il tratto sotto
        il mouse è quello del menu. -> (c'è almeno un nodo scelto, c'è un tratto sotto il mouse)"""
        self._ctx = None
        if self._stale():
            self._load(keep=True)
        if not self.items:
            return False, False
        view_pt = QPointF(view_pt)
        tf = self.cv.bed_to_view_tf()
        h = self._hit(view_pt, tf)
        if h is not None and h[0] == "node":
            ref = (h[1], h[2], h[3])
            if ref not in self.sel:
                self.sel = [ref]
            self.hover, self.hover_seg = ("node",) + ref, None
            self._ctx = (view_pt, self.hover, None)
            return True, False
        inv, ok = tf.inverted()
        bed = inv.map(view_pt) if ok else None
        self.hover = None
        self.hover_seg = self._hit_seg(bed) if bed is not None else None
        if self.hover_seg is not None:
            self.sel = []  # il comando è per il tratto (D toglie il tratto, non i nodi scelti prima)
            self._ctx = (view_pt, None, self.hover_seg)
            return False, True
        return False, False

    def command(self, k, shift=False):
        """Lo stesso comando del tasto k (dal menu): stessa strada della tastiera, niente di diverso. Vale per il nodo
        o il tratto del clic destro, anche se nel frattempo il mouse si è mosso sopra il menu."""
        ctx, self._ctx = self._ctx, None
        if ctx is not None and not self._stale():
            node, seg = ctx[1], ctx[2]
            if node is not None and not self._valid(node[1:]):
                node = None
            if seg is not None and not (self._valid((seg[0], seg[1], seg[2])) and self._valid((seg[0], seg[1], seg[3]))):
                seg = None
            self.hover, self.hover_seg = node, seg
        class _Key:
            def __init__(self, key, mods):
                self._k, self._m = key, mods

            def key(self):
                return self._k

            def modifiers(self):
                return self._m
        done = self.key(_Key(k, Qt.ShiftModifier if shift else Qt.NoModifier))
        self.cv.viewport().update()
        return done

    def key(self, e):
        k = e.key()
        shift = bool(e.modifiers() & Qt.ShiftModifier)
        if k == Qt.Key_Escape:
            if self.sel:  # 0.19.5: prima toglie la scelta dei nodi, poi torna a Selezione
                self.sel = []
                return True
            self.cv.set_tool("select")
            return True
        steps = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, 1), Qt.Key_Down: (0, -1)}
        if k in steps:  # come le forme con Selezione: 1 mm, Maiusc 10, Ctrl 0,1. Senza nodi scelti non si muove niente
            d = 10.0 if shift else (0.1 if e.modifiers() & Qt.ControlModifier else 1.0)
            self.shift_nodes(steps[k][0] * d, steps[k][1] * d, again=e.isAutoRepeat())
            return True
        if k == Qt.Key_A and e.modifiers() & Qt.ControlModifier:
            self.select_all_nodes()
            return True
        if k == Qt.Key_J:
            return self.join_selected("connect" if shift else "merge")
        refs = self._targets()
        if refs and k in (Qt.Key_D, Qt.Key_Delete, Qt.Key_Backspace):
            return self.delete_nodes(refs)
        if refs and k == Qt.Key_C:
            return self._op(lambda: [nodes.set_corner(self._node(r)) for r in refs], [r[0] for r in refs])
        if refs and k == Qt.Key_S:
            return self._op(lambda: [nodes.set_smooth(self.items[r[0]].subs[r[1]], r[2]) for r in refs],
                            [r[0] for r in refs])
        one = refs[-1] if refs else None
        if one and k == Qt.Key_B:
            kk, si, ni = one
            self.cur = kk
            self.sel = []
            self.items[kk].broken = True  # il percorso aperto qui resta aperto anche se finisce dove comincia
            return self._op(lambda: nodes.break_at(self.items[kk].subs, si, ni), [kk])
        if one and k == Qt.Key_A:
            kk, si, ni = one
            self.cur = kk
            return self.fillet_node(si, ni)
        if self.hover_seg and k in (Qt.Key_I, Qt.Key_M):
            kk, si, i, j, t, q = self.hover_seg
            tt = 0.5 if k == Qt.Key_M else t
            return self._op(lambda: nodes.insert_node(self.items[kk].subs[si], i, j, tt), [kk])
        if self.hover_seg and k == Qt.Key_L:
            kk, si, i, j, t, q = self.hover_seg
            return self._op(lambda: nodes.straighten(self.items[kk].subs[si], i, j), [kk])
        if self.hover_seg and k == Qt.Key_D:
            kk, si, i, j, t, q = self.hover_seg
            self.cur = kk
            n_items = len(self.items)
            done = self._op(lambda: self._delete_segment(si, i, j), [kk])
            if len(self.items) > n_items:  # 0.20.6: la linea è stata divisa in due linee
                self.ed.selection_changed.emit()
                self.cv.status.emit(tr("Tratto tolto: ora sono due linee separate"))
            return done
        return False

    # ---- barretta dei comandi dei nodi (0.23.18, Ale 16/12): comandi per nome, senza il mouse sopra il nodo
    NODE_CMDS = ("delete", "break", "corner", "smooth", "symmetric", "nohandles", "fillet")
    SEG_CMDS = ("mid", "straight", "curve", "cut_seg")
    ALL_CMDS = NODE_CMDS + SEG_CMDS + ("join", "connect", "select_all")

    def _take_ctx(self):
        """Il nodo o il tratto del tasto destro, se il comando arriva da quel menu; dalla barretta non c'è, e allora
        nodo e tratto «sotto il mouse» di prima non valgono (il mouse è sulla barretta)."""
        ctx, self._ctx = self._ctx, None
        self.hover = self.hover_seg = None
        if ctx is None:
            return
        if self._stale():
            return
        node, seg = ctx[1], ctx[2]
        if node is not None and self._valid(node[1:]):
            self.hover = node
        if seg is not None and self._valid((seg[0], seg[1], seg[2])) and self._valid((seg[0], seg[1], seg[3])):
            self.hover_seg = seg

    def chosen_segments(self, use_hover=True):
        """Tratti su cui agire: quello del tasto destro, se c'è; altrimenti ogni tratto con tutti e due i nodi
        selezionati. -> [(k, si, i, j)]"""
        if use_hover and self.hover_seg is not None:
            kk, si, i, j, t, q = self.hover_seg
            return [(kk, si, i, j)]
        by = {}
        for k, si, ni in self.sel:
            if self._valid((k, si, ni)):
                by.setdefault((k, si), set()).add(ni)
        out = []
        for (k, si), chosen in sorted(by.items()):
            out += [(k, si, i, j) for i, j in nodes.selected_segments(self.items[k].subs[si], chosen)]
        return out

    def panel_state(self):
        """-> {comando: (si può, perché no)}. Lo usa la barretta per i pulsanti grigi e i suggerimenti."""
        if self.drag is None and not self._txn and self.items and self._stale():
            self._load(keep=True)  # mai a metà di un trascinamento: la barretta si aggiorna da sola ogni tanto
        refs = [r for r in self.sel if self._valid(r)]
        segs = self.chosen_segments(use_hover=False)  # il mouse è sulla barretta: conta solo la selezione
        no_node = tr("Seleziona uno o più nodi (clic, Ctrl+clic o rettangolo)")
        one = tr("Seleziona un nodo solo")
        no_seg = tr("Seleziona i due nodi alle estremità del tratto")
        st = {}
        for c in ("delete", "corner", "smooth", "symmetric", "nohandles"):
            st[c] = (bool(refs), no_node)
        st["break"] = st["fillet"] = (len(refs) == 1, one if refs else no_node)
        for c in ("mid", "straight", "curve"):
            st[c] = (bool(segs), no_seg)
        st["cut_seg"] = (len(segs) == 1, tr("Seleziona i due nodi di un tratto solo") if segs else no_seg)
        ends = len(refs) == 2 and all(nodes.is_open_end(self.items[k].subs, si, ni) for k, si, ni in refs)
        st["join"] = st["connect"] = (ends, tr("Seleziona due estremi di linee aperte"))
        st["select_all"] = (bool(self.items), tr("Seleziona prima le forme da modificare"))
        return st

    def run(self, cmd):
        """Un comando per nome (barretta dei nodi e tasto destro). -> True se è stato eseguito o spiegato."""
        self._take_ctx()
        if self._stale():
            self._load(keep=True)
        if cmd == "select_all":
            self.select_all_nodes()
            return True
        if cmd in ("join", "connect"):
            return self.join_selected("merge" if cmd == "join" else "connect")
        if cmd in self.NODE_CMDS:
            refs = self._targets()
            if not refs:
                self.cv.status.emit(tr("Seleziona uno o più nodi (clic, Ctrl+clic o rettangolo)"))
                return True
            ks = [r[0] for r in refs]
            if cmd == "delete":
                return self.delete_nodes(refs)
            if cmd == "corner":
                return self._op(lambda: [nodes.set_corner(self._node(r)) for r in refs], ks)
            if cmd == "smooth":
                return self._op(lambda: [nodes.set_smooth(self.items[r[0]].subs[r[1]], r[2]) for r in refs], ks)
            if cmd == "symmetric":
                return self._op(lambda: [nodes.set_symmetric(self.items[r[0]].subs[r[1]], r[2]) for r in refs], ks)
            if cmd == "nohandles":
                return self._op(lambda: [nodes.remove_handles(self._node(r)) for r in refs], ks)
            if len(refs) != 1:
                self.cv.status.emit(tr("Seleziona un nodo solo"))
                return True
            kk, si, ni = refs[0]
            self.cur = kk
            if cmd == "break":
                self.sel = []
                self.items[kk].broken = True
                return self._op(lambda: nodes.break_at(self.items[kk].subs, si, ni), [kk])
            return self.fillet_node(si, ni)
        if cmd in self.SEG_CMDS:
            segs = self.chosen_segments()
            if not segs:
                self.cv.status.emit(tr("Seleziona i due nodi alle estremità del tratto"))
                return True
            ks = [g[0] for g in segs]
            if cmd == "straight":
                return self._op(lambda: [nodes.straighten(self.items[k].subs[si], i, j) for k, si, i, j in segs], ks)
            if cmd == "curve":
                return self._op(lambda: [nodes.curve_segment(self.items[k].subs[si], i, j) for k, si, i, j in segs], ks)
            if cmd == "mid":
                by = {}
                for k, si, i, j in segs:
                    by.setdefault((k, si), []).append((i, j))
                self.sel = []  # gli indici dei nodi cambiano
                done = self._op(lambda: [nodes.insert_midpoints(self.items[k].subs[si], v) for (k, si), v in by.items()],
                                ks)
                self.cv.status.emit(tr("Nodi aggiunti: {0}", len(segs)))
                return done
            if len(segs) != 1:
                self.cv.status.emit(tr("Seleziona i due nodi di un tratto solo"))
                return True
            kk, si, i, j = segs[0]
            self.cur = kk
            n_items = len(self.items)
            done = self._op(lambda: self._delete_segment(si, i, j), [kk])
            if len(self.items) > n_items:
                self.ed.selection_changed.emit()
                self.cv.status.emit(tr("Tratto tolto: ora sono due linee separate"))
            return done
        return False

    # ---- unione di due nodi (0.19.5)
    def join_selected(self, mode="merge"):
        """J = fondi i due estremi selezionati in un punto a metà strada; Maiusc+J = collegali con un tratto dritto.
        Due forme diverse diventano una sola, sul livello della forma del primo nodo selezionato."""
        refs = [r for r in self.sel if self._valid(r)]
        if len(refs) != 2:
            self.cv.status.emit(tr("Unisci nodi: seleziona due estremi (Ctrl+clic sul secondo)"))
            return True
        (ka, sa, na), (kb, sb, nb) = refs
        ia, ib = self.items[ka], self.items[kb]
        if not (nodes.is_open_end(ia.subs, sa, na) and nodes.is_open_end(ib.subs, sb, nb)):
            self.cv.status.emit(tr("Si possono unire solo due estremi di linee aperte"))
            return True
        # prova su una copia: niente annulla inutili se non si può
        if ka == kb:
            test = [s.copy() for s in ia.subs]
            why = nodes.join_two(test, (sa, na), (sb, nb), mode)
        else:
            test = [s.copy() for s in ia.subs] + [s.copy() for s in ib.subs]
            why = nodes.join_two(test, (sa, na), (len(ia.subs) + sb, nb), mode)
        if why:
            self.cv.status.emit(why)
            return True
        self.ed.begin(tr("Unisci nodi") if mode == "merge" else tr("Collega nodi"))
        self._txn = True
        self._ensure_path([ka, kb])
        if ka == kb:
            nodes.join_two(ia.subs, (sa, na), (sb, nb), mode)
        else:
            off = len(ia.subs)
            ia.subs.extend(ib.subs)
            nodes.join_two(ia.subs, (sa, na), (off + sb, nb), mode)
            gone = ib.shape
            self.ed.doc.shapes.remove(gone)
            self.ed.selection = [x for x in self.ed.selection if x is not gone]
            self.items.pop(kb)
            ka = ka if ka < kb else ka - 1
        self.cur = ka
        self.sel = []
        self.items[ka].shape.set_path(nodes.to_path(self.items[ka].subs))
        self.ed.preview_changed()
        self._finish()
        self.ed.selection_changed.emit()
        self.cv.status.emit(tr("Nodi uniti") if mode == "merge" else tr("Nodi collegati"))
        return True

    # ---- Allinea e Distribuisci sui nodi selezionati (0.19.6)
    def arrange_nodes(self, kind, axis=None):
        """kind: left | right | top | bottom | hcenter | vcenter | center (riferimento: ingombro dei nodi scelti, Y in
        su come per le forme) oppure "distribute" con axis "h"/"v" (distanze uguali fra il primo e l'ultimo nodo
        lungo l'asse, che restano fermi). Le maniglie seguono il nodo. -> True se ha fatto qualcosa."""
        if self._stale():  # forme cambiate da fuori (Annulla, altre finestre): si ricaricano tenendo la scelta
            self._load(keep=True)
        refs = list(dict.fromkeys(r for r in self.sel if self._valid(r)))
        need = 3 if kind == "distribute" else 2
        if len(refs) < need:
            self.cv.status.emit(tr("Seleziona almeno tre nodi da distribuire") if need == 3 else
                                tr("Seleziona almeno due nodi da allineare"))
            return False
        pts = [self._node(r).pt() for r in refs]
        xs, ys = [q[0] for q in pts], [q[1] for q in pts]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        target = {}
        if kind == "distribute":
            i = 0 if axis == "h" else 1
            order = sorted(range(len(refs)), key=lambda k: (pts[k][i], pts[k][1 - i]))
            a, b = pts[order[0]][i], pts[order[-1]][i]
            step = (b - a) / (len(order) - 1)
            for n, k in enumerate(order[1:-1], start=1):
                q = list(pts[k])
                q[i] = a + step * n
                target[k] = tuple(q)
        else:
            for k, (x, y) in enumerate(pts):
                nx = {"left": x0, "right": x1, "hcenter": (x0 + x1) / 2, "center": (x0 + x1) / 2}.get(kind, x)
                ny = {"bottom": y0, "top": y1, "vcenter": (y0 + y1) / 2, "center": (y0 + y1) / 2}.get(kind, y)
                target[k] = (nx, ny)
        moves = [(refs[k], q[0] - pts[k][0], q[1] - pts[k][1]) for k, q in target.items()]
        moves = [m for m in moves if abs(m[1]) > 1e-12 or abs(m[2]) > 1e-12]
        if not moves:
            return False
        keep = [(self.items[k].shape.id, si, ni) for k, si, ni in self.sel]
        label = tr("Distribuisci nodi") if kind == "distribute" else tr("Allinea nodi")

        def do():
            for r, dx, dy in moves:
                self._node(r).move(dx, dy)
        self._ensure_path([r[0] for r, _, _ in moves], label)
        do()
        self._push([r[0] for r, _, _ in moves])
        self._finish()
        by_id = {it.shape.id: k for k, it in enumerate(self.items)}  # la scelta dei nodi resta
        self.sel = [(by_id[i], si, ni) for i, si, ni in keep if i in by_id and self._valid((by_id[i], si, ni))]
        self.cv.viewport().update()
        return True

    def ask_radius(self):
        """Raggio del raccordo (si ricorda l'ultimo usato). None = annullato."""
        from PySide6.QtWidgets import QInputDialog

        last = float(self.cv.tool_options.get("fillet_radius", 3.0))
        r, ok = QInputDialog.getDouble(self.cv, tr("Arrotonda lo spigolo"), tr("Raggio del raccordo (mm)"), last,
                                       0.01, 1000.0, 2)
        return r if ok else None

    def fillet_node(self, si, ni, r=None):
        """0.17.13: tasto A sul nodo: arrotonda quello spigolo (raccordo su un angolo solo). Forma: quella principale."""
        if r is None:
            r = self.ask_radius()
            if r is None:
                return True
        self.cv.tool_options["fillet_radius"] = r
        why = nodes.fillet(self.subs[si].copy(), ni, r)  # prima una prova su una copia: niente annulla inutili
        if why:
            self.cv.status.emit(why)
            return True
        self.sel = []
        k = self.cur
        return self._op(lambda: nodes.fillet(self.items[k].subs[si], ni, r), [k])

    def _delete_segment(self, si, i, j):
        subs = self.subs
        sp = subs[si]
        if sp.closed:
            # apre il percorso togliendo il segmento i -> j
            nodes_ = sp.nodes[j:] + sp.nodes[:j]
            nodes_[0].cin = None
            nodes_[-1].cout = None
            subs[si] = nodes.SubPath(nodes_, False)
        else:
            a = nodes.SubPath(sp.nodes[:i + 1], False)
            b = nodes.SubPath(sp.nodes[j:], False)
            a.nodes[-1].cout = None
            b.nodes[0].cin = None
            if len(a.nodes) >= 2 and len(b.nodes) >= 2:
                # 0.20.6 (rapporto FLC-20261117-1900-E1C9: «elimino il pezzo con la D e viene comunque evidenziata
                # tutta la linea»): tolto un tratto in mezzo, i due pezzi sono due linee separate, non una forma
                # sola in due pezzi. Il secondo pezzo va in una forma nuova, stesso livello, subito sopra; tutte e
                # due restano in modifica
                subs[si:si + 1] = [a]
                it = self.items[self.cur]
                new = PathShape(nodes.to_path([b]), layer=it.shape.layer)
                shapes = self.ed.doc.shapes
                shapes.insert(shapes.index(it.shape) + 1, new)
                self.ed.selection.append(new)
                item = _NodeItem(new)
                item.began = True
                self.items.append(item)
            else:
                subs[si:si + 1] = [x for x in (a, b) if len(x.nodes) >= 2]
        self.sel = []

    def draw(self, p, tf):
        self._fresh()
        self._tell()
        if not self.items:
            return
        if self.hover_seg:  # 0.18.8: dopo aver tolto dei nodi il tratto evidenziato può non esistere più
            k, si, i, j = self.hover_seg[:4]
            if k >= len(self.items) or si >= len(self.items[k].subs) or max(i, j) >= len(self.items[k].subs[si].nodes):
                self.hover_seg = None
        if self.hover_seg:
            k, si, i, j, t, q = self.hover_seg
            sp = self.items[k].subs[si]
            seg = QPainterPath()
            a = sp.nodes[i]
            seg.moveTo(*a.pt())
            if sp.is_curve(i, j):
                _, c1, c2, e = sp.bezier(i, j)
                seg.cubicTo(c1[0], c1[1], c2[0], c2[1], e[0], e[1])
            else:
                seg.lineTo(*sp.nodes[j].pt())
            p.setPen(_pen("#FFD43B", 2.5))
            p.setBrush(Qt.NoBrush)
            p.drawPath(tf.map(seg))
        sel = set(self.sel)
        single = self.sel[-1] if len(self.sel) == 1 else None
        for k, it in enumerate(self.items):
            for si, sp in enumerate(it.subs):
                for ni, nd in enumerate(sp.nodes):
                    v = tf.map(QPointF(*nd.pt()))
                    ref = (k, si, ni)
                    selected = ref in sel
                    if single == ref:  # le maniglie solo quando il nodo selezionato è uno
                        p.setPen(_pen(C["muted"], 1))
                        for h in (nd.cin, nd.cout):
                            if h:
                                hv = tf.map(QPointF(*h))
                                p.drawLine(v, hv)
                                p.setBrush(QColor(C["accent_hi"]))
                                p.drawEllipse(hv, 3.5, 3.5)
                    hovered = self.hover and self.hover[0] == "node" and self.hover[1:] == ref
                    fill = C["accent"] if selected else ("#FFD43B" if hovered else "#FFFFFF")
                    p.setPen(_pen(C["accent_lo"] if not selected else "#FFFFFF", 1))
                    p.setBrush(QColor(fill))
                    if nd.smooth:
                        p.drawEllipse(v, 4, 4)
                    else:
                        p.drawRect(QRectF(v.x() - 3.5, v.y() - 3.5, 7, 7))
                    if ni == 0 and not sp.closed:
                        p.setPen(_pen(C["success"], 1.5))
                        p.setBrush(Qt.NoBrush)
                        p.drawEllipse(v, 7, 7)
        if self.band is not None:
            a, b = self.band
            p.setPen(_pen(C["accent_hi"], 1, Qt.DashLine))
            p.setBrush(QColor(77, 171, 247, 30))
            p.drawRect(QRectF(a, b).normalized())


# ======================================================================= penna (linee e Bézier)
class PenTool(Tool):
    name = "line"
    label = tr("Linee e curve")

    def __init__(self, cv):
        super().__init__(cv)
        self.nodes = []
        self.dragging = False
        self.cursor_pt = None
        self.guida = None  # 0.23.15: (ax, ay, angolo in radianti) finché Maiusc tiene la direzione; None altrimenti
        self._mouse = None  # l'ultimo punto del mouse sul piano e se Alt era premuto (per quando si tocca Maiusc)

    def deactivate(self):
        self.guida = None
        self._finish(switch=False)

    def _punto(self, p, shift, alt):
        """0.23.15 (richieste di un utente): il punto dove va il prossimo nodo, lo stesso che si vede in anteprima.
        Senza Maiusc: gli agganci di sempre e, se nessuno è vicino, il bordo delle forme (a squadra dall'ultimo nodo,
        poi il punto più vicino del contorno; mai le foto). Con Maiusc: la direzione resta a passi di 45° come prima
        (stesso conto di _constrain) e se la guida incontra un bordo vicino al mouse la linea si ferma lì.
        Alt, come prima, toglie ogni aggancio."""
        self.guida = None
        if alt:
            self.cv.snap_hint = None
            return self._constrain(p, shift)
        if not (shift and self.nodes):
            a = self.nodes[-1] if self.nodes else None
            return self.aggancia(p, QPointF(a.x, a.y) if a is not None else None, tieni_griglia=True)
        a = self.nodes[-1]
        q0 = self.cv.snap(p)
        h = self.cv.snap_hint
        q = self._constrain(q0, True)
        if h is not None and h[1] in self.PUNTI:
            # 0.25.0 (Jonny, rapporto 8999): agganciati a un nodo un po' fuori dalla direzione si teneva la lunghezza fino
            # al nodo, e la linea lo superava di qualche centesimo. Ora ci arriva davanti a squadra; se il nodo sta
            # sulla direzione, la linea finisce proprio lì
            ux, uy = q.x() - a.x, q.y() - a.y
            n = math.hypot(ux, uy)
            if n > 1e-9:
                ux, uy = ux / n, uy / n
                t = (q0.x() - a.x) * ux + (q0.y() - a.y) * uy
                q = QPointF(a.x + t * ux, a.y + t * uy)
                if math.hypot(q.x() - q0.x(), q.y() - q0.y()) <= 1e-3:
                    self.guida = (a.x, a.y, math.atan2(uy, ux))
                    return q0
        if math.hypot(q.x() - a.x, q.y() - a.y) <= 1e-9:
            return q
        ang = math.atan2(q.y() - a.y, q.x() - a.x)
        self.guida = (a.x, a.y, ang)
        if math.hypot(q.x() - q0.x(), q.y() - q0.y()) > 1e-6:
            self.cv.snap_hint = None  # il rombo dell'aggancio non resta dove il nodo non va
        if self.cv.snap_objects:
            from ..core import lati

            tol = self.cv.px(9)
            f = lati.incrocio_con_retta(self.contorni(q, tol), a.x, a.y, math.cos(ang), math.sin(ang), q.x(), q.y(), tol)
            if f is not None:
                q = QPointF(*f)
                self.cv.snap_hint = (q, "sul bordo")
        return q

    def maiusc(self, premuto):
        """Maiusc premuto o lasciato a mouse fermo: guida e anteprima si aggiornano subito."""
        if self._mouse is None or self.dragging:
            return
        p, alt = self._mouse
        self.cursor_pt = self._punto(p, premuto, alt)

    def _constrain(self, p, shift):
        if not shift or not self.nodes:
            return p
        a = self.nodes[-1]
        dx, dy = p.x() - a.x, p.y() - a.y
        ang = math.atan2(dy, dx)
        ang = round(ang / (math.pi / 4)) * (math.pi / 4)
        L = math.hypot(dx, dy)
        return QPointF(a.x + L * math.cos(ang), a.y + L * math.sin(ang))

    def press(self, e, p):
        shift, ctrl, alt = _mods(e)
        if e.button() == Qt.RightButton:
            self._finish()
            return
        q = self._punto(p, shift, alt)
        if len(self.nodes) >= 2:
            first = self.cv.to_view(QPointF(self.nodes[0].x, self.nodes[0].y))
            if math.hypot(first.x() - e.position().x(), first.y() - e.position().y()) <= 8:
                self._finish(close=True)
                return
        self.nodes.append(nodes.Node(q.x(), q.y()))
        self.dragging = True
        self.guida = None

    def move(self, e, p):
        shift, ctrl, alt = _mods(e)
        self._mouse = (QPointF(p), alt)
        if self.dragging and self.nodes:  # si sta tirando la maniglia della curva: tutto come prima
            self.guida = None
            q = p if alt else self.cv.snap(p)
            nd = self.nodes[-1]
            if math.hypot(q.x() - nd.x, q.y() - nd.y) > self.cv.px(3):
                nd.cout = (q.x(), q.y())
                nd.cin = (2 * nd.x - q.x(), 2 * nd.y - q.y())
                nd.smooth = True
            self.cursor_pt = self._constrain(q, shift)
        else:
            self.cursor_pt = self._punto(p, shift, alt)
        if self.nodes:
            a = self.nodes[-1]
            dx, dy = self.cursor_pt.x() - a.x, self.cursor_pt.y() - a.y
            self.cv.status.emit(f"Linea  L {math.hypot(dx, dy):.2f} mm  ·  {math.degrees(math.atan2(dy, dx)):.1f}°"
                                "  ·  clic: nodo  ·  trascina: curva  ·  Invio o clic destro: fine")

    def release(self, e, p):
        self.dragging = False

    def double_click(self, e, p):
        if self.nodes:
            self.nodes.pop()  # il doppio clic ha aggiunto un nodo in più
        self._finish()

    def _finish(self, close=False, switch=True):
        nds = self.nodes
        self.nodes = []
        self.dragging = False
        self.guida = None
        if len(nds) < 2:
            return
        sp = nodes.SubPath(nds, closed=close)
        shape = PathShape(nodes.to_path([sp]), layer=self.ed.current_layer)
        self.ed.add([shape], tr("Disegna linea"))
        if switch:
            self.cv.tool_done()  # finito il disegno si torna alla selezione (salvo strumento bloccato, 0.19.0)

    def wants_key(self, e):
        return e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape, Qt.Key_Backspace)

    def key(self, e):
        k = e.key()
        if k in (Qt.Key_Return, Qt.Key_Enter):
            self._finish()
            return True
        if k == Qt.Key_Escape:
            if self.nodes:
                self._finish()
            else:
                self.cv.set_tool("select")
            return True
        if k == Qt.Key_Backspace and self.nodes:
            self.nodes.pop()
            self.guida = None  # la guida partiva dal nodo tolto: torna al primo movimento
            return True
        return False

    def guida_vista(self, tf):
        """I due estremi della guida in pixel della vista (dal nodo fino al bordo della vista, nei due versi) e la
        scritta con l'angolo; None se non c'è guida. L'angolo è quello della barra di stato."""
        if self.guida is None or not self.nodes:
            return None
        ax, ay, ang = self.guida
        o = tf.map(QPointF(ax, ay))
        v = tf.map(QPointF(ax + math.cos(ang), ay + math.sin(ang)))
        dx, dy = v.x() - o.x(), v.y() - o.y()
        n = math.hypot(dx, dy)
        if n <= 1e-9:
            return None
        dx, dy = dx / n, dy / n
        vp = self.cv.viewport().rect()
        lungo = 2.0 * (vp.width() + vp.height()) + math.hypot(o.x(), o.y())
        gradi = math.degrees(ang)
        return (QPointF(o.x() - dx * lungo, o.y() - dy * lungo), QPointF(o.x() + dx * lungo, o.y() + dy * lungo),
                f"{0.0 if abs(gradi) < 0.05 else gradi:.0f}°")

    def draw(self, p, tf):
        if not self.nodes:
            return
        g = self.guida_vista(tf)
        if g is not None:  # sotto la linea che si sta disegnando
            pen = _pen(C["accent_hi"], 1)
            pen.setStyle(Qt.DashLine)
            col = QColor(C["accent_hi"])
            col.setAlpha(150)
            pen.setColor(col)
            p.setPen(pen)
            p.drawLine(g[0], g[1])
            if self.cursor_pt is not None:
                v = tf.map(self.cursor_pt)
                p.setFont(style.ui_font(8))
                p.setPen(QColor(C["accent_hi"]))
                p.drawText(QPointF(v.x() + 12, v.y() + 16), g[2])
        path = nodes.to_path([nodes.SubPath(self.nodes, False)])
        if self.cursor_pt is not None:
            last = self.nodes[-1]
            if last.cout:
                path.cubicTo(last.cout[0], last.cout[1], self.cursor_pt.x(), self.cursor_pt.y(),
                             self.cursor_pt.x(), self.cursor_pt.y())
            else:
                path.lineTo(self.cursor_pt)
        p.setPen(_pen(C["accent_hi"], 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawPath(tf.map(path))
        for i, nd in enumerate(self.nodes):
            v = tf.map(QPointF(nd.x, nd.y))
            p.setBrush(QColor("#FFFFFF" if i else C["success"]))
            p.setPen(_pen(C["accent_lo"], 1))
            p.drawRect(QRectF(v.x() - 3.5, v.y() - 3.5, 7, 7))


class FreehandTool(Tool):
    """Mano libera (0.19.6): premi e trascina; al rilascio il tratto diventa un tracciato levigato (core/simplify),
    sul livello corrente, con un solo passo di Annulla. Finire vicino al punto di partenza chiude la forma.
    Il primo punto si aggancia come negli altri strumenti (Alt no); i punti del tratto seguono il mouse."""
    name = "freehand"
    label = tr("Mano libera")
    SMOOTH_PX = 2.5  # levigatura: scarto ammesso, in pixel dello schermo (convertiti in mm con lo zoom)
    CLOSE_PX = 8  # finire così vicino al punto di partenza chiude la forma
    MIN_PX = 4  # un tratto più corto è un clic: non disegna niente
    STEP_PX = 1.0  # distanza minima fra due punti raccolti
    ANGLE = 60.0  # spigoli vivi sopra questo cambio di direzione

    def __init__(self, cv):
        super().__init__(cv)
        self.pts = []
        self.active = False

    def deactivate(self):
        self.cancel()

    def cancel(self):
        self.pts = []
        self.active = False

    def press(self, e, p):
        if e.button() == Qt.RightButton:
            if self.active:  # tasto destro durante il tratto: annullato
                self.cancel()
                self.cv.viewport().update()
            return
        if e.button() != Qt.LeftButton:
            return
        q = self._snap(e, p)
        self.pts = [(q.x(), q.y())]
        self.active = True

    def move(self, e, p):
        if not self.active:
            self._hover_snap(e, p)
            self.cv.status.emit(tr("Mano libera: premi e trascina per disegnare · finisci sul punto di partenza per "
                                   "chiudere · Esc annulla il tratto"))
            return
        last = self.pts[-1]
        if math.hypot(p.x() - last[0], p.y() - last[1]) >= self.cv.px(self.STEP_PX):
            self.pts.append((p.x(), p.y()))

    def release(self, e, p):
        if not self.active or e.button() != Qt.LeftButton:
            return
        last = self.pts[-1]
        if math.hypot(p.x() - last[0], p.y() - last[1]) > 1e-9:
            self.pts.append((p.x(), p.y()))
        pts = self.pts
        self.cancel()
        shape = self.build(pts)
        self.cv.viewport().update()
        if shape is None:
            return
        self.ed.add([shape], tr("Disegno a mano libera"))
        self.cv.tool_done()

    def build(self, pts):
        """Punti del tratto (mm del piano) -> PathShape levigato, o None se il tratto è troppo corto."""
        from ..core import simplify

        if len(pts) < 2:
            return None
        length = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
        if length < self.cv.px(self.MIN_PX):
            return None
        close = self.cv.px(self.CLOSE_PX)
        closed = len(pts) > 3 and math.dist(pts[0], pts[-1]) <= close and length > 3 * close
        if closed:
            while len(pts) > 3 and math.dist(pts[0], pts[-1]) < self.cv.px(self.STEP_PX):
                pts = pts[:-1]  # gli ultimi punti sopra la partenza: la chiusura li sostituisce
        sp = nodes.SubPath([nodes.Node(x, y) for x, y in pts], closed)
        new, _ = simplify.simplify_subpath(sp, simplify.clamp_tol(self.cv.px(self.SMOOTH_PX)), self.ANGLE)
        return PathShape(nodes.to_path([new or sp]), layer=self.ed.current_layer)

    def wants_key(self, e):
        return e.key() == Qt.Key_Escape

    def key(self, e):
        if e.key() == Qt.Key_Escape:
            if self.active:
                self.cancel()
                self.cv.viewport().update()
            else:
                self.cv.set_tool("select")
            return True
        return False

    def draw(self, p, tf):
        if not self.active or len(self.pts) < 2:
            return
        path = QPainterPath()
        path.moveTo(*self.pts[0])
        for q in self.pts[1:]:
            path.lineTo(*q)
        p.setPen(_pen(C["accent_hi"], 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawPath(tf.map(path))


# ======================================================================= forme
class ShapeTool(Tool):
    kind = "rect"

    def __init__(self, cv):
        super().__init__(cv)
        self.a = None
        self.b = None

    def press(self, e, p):
        if e.button() != Qt.LeftButton:
            return
        _, _, alt = _mods(e)
        self.a = p if alt else self.cv.snap(p)
        self.b = self.a

    def move(self, e, p):
        shift, ctrl, alt = _mods(e)
        if self.a is None:
            self._hover_snap(e, p)
            return
        self.b = p if alt else self.cv.snap(p)
        r = self._rect(shift, ctrl)
        self.cv.status.emit(tr("{0}  {1:.2f} × {2:.2f} mm   Maiusc: proporzionale   Ctrl: dal centro", self.label, r.width(), r.height()))

    def _rect(self, shift, ctrl):
        a, b = self.a, self.b
        dx, dy = b.x() - a.x(), b.y() - a.y()
        if shift:
            m = max(abs(dx), abs(dy))
            dx = math.copysign(m, dx or 1)
            dy = math.copysign(m, dy or 1)
        if ctrl:
            return QRectF(a.x() - abs(dx), a.y() - abs(dy), 2 * abs(dx), 2 * abs(dy))
        return QRectF(QPointF(a.x(), a.y()), QPointF(a.x() + dx, a.y() + dy)).normalized()

    def release(self, e, p):
        if self.a is None:
            return
        shift, ctrl, _ = _mods(e)
        r = self._rect(shift, ctrl)
        if r.width() < self.cv.px(4) and r.height() < self.cv.px(4):
            r = QRectF(self.a.x(), self.a.y(), 20, 20)  # clic semplice: forma da 20 mm
        s = self.make(r)
        s.apply(QTransform.fromTranslate(r.left(), r.top()))
        self.a = self.b = None
        self.ed.add([s], f"Disegna {self.label.lower()}")
        self.cv.tool_done()

    def make(self, r):
        raise NotImplementedError

    def draw(self, p, tf):
        if self.a is None:
            return
        from PySide6.QtWidgets import QApplication

        mods = QApplication.keyboardModifiers()
        r = self._rect(bool(mods & Qt.ShiftModifier), bool(mods & Qt.ControlModifier))
        s = self.make(r)
        s.apply(QTransform.fromTranslate(r.left(), r.top()))
        p.setPen(_pen(C["accent_hi"], 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawPath(tf.map(s.path()))


class RectTool(ShapeTool):
    name = "rect"
    label = tr("Rettangolo")

    def make(self, r):
        return RectShape(max(r.width(), 0.01), max(r.height(), 0.01), self.cv.tool_options.get("corner_radius", 0.0),
                         layer=self.ed.current_layer)


class EllipseTool(ShapeTool):
    name = "ellipse"
    label = tr("Ellisse")

    def make(self, r):
        return EllipseShape(max(r.width(), 0.01), max(r.height(), 0.01), layer=self.ed.current_layer)


class PolygonTool(ShapeTool):
    name = "polygon"
    label = tr("Poligono")

    def make(self, r):
        o = self.cv.tool_options
        return PolygonShape(max(r.width(), 0.01), max(r.height(), 0.01), o.get("sides", 6), 0.0,
                            layer=self.ed.current_layer)


class StarTool(ShapeTool):
    name = "star"
    label = tr("Stella")

    def make(self, r):
        o = self.cv.tool_options
        return PolygonShape(max(r.width(), 0.01), max(r.height(), 0.01), o.get("star_points", 5),
                            o.get("star_ratio", 0.5), layer=self.ed.current_layer)


class SpecialTool(ShapeTool):
    """Forme della galleria: freccia, cuore, ingranaggio, scudo, medaglia… Maiusc = proporzioni naturali."""

    name = "special"
    label = tr("Forme")

    def _form(self):
        return self.cv.tool_options.get("special", "arrow")

    def _rect(self, shift, ctrl):
        if not shift:
            return super()._rect(False, ctrl)
        from ..core import shapes_lib

        asp = shapes_lib.natural_aspect(self._form())
        a, b = self.a, self.b
        dx, dy = b.x() - a.x(), b.y() - a.y()
        w = max(abs(dx), abs(dy) * asp)
        h = w / asp
        dx, dy = math.copysign(w, dx or 1), math.copysign(h, dy or 1)
        if ctrl:
            return QRectF(a.x() - abs(dx), a.y() - abs(dy), 2 * abs(dx), 2 * abs(dy))
        return QRectF(QPointF(a.x(), a.y()), QPointF(a.x() + dx, a.y() + dy)).normalized()

    def release(self, e, p):
        if self.a is not None:
            shift, ctrl, _ = _mods(e)
            r = self._rect(shift, ctrl)
            if r.width() < self.cv.px(4) and r.height() < self.cv.px(4):  # clic: misura naturale, 30 mm di larghezza
                from ..core import shapes_lib

                asp = shapes_lib.natural_aspect(self._form())
                self.b = QPointF(self.a.x() + 30, self.a.y() + 30 / asp)
                s = self.make(QRectF(self.a, self.b).normalized())
                s.apply(QTransform.fromTranslate(self.a.x(), self.a.y()))
                self.a = self.b = None
                self.ed.add([s], f"Disegna {s.describe().lower()}")
                self.cv.tool_done()
                return
        super().release(e, p)

    def make(self, r):
        from ..core.document import SpecialShape

        f = self._form()
        return SpecialShape(f, max(r.width(), 0.01), max(r.height(), 0.01),
                            self.cv.tool_options.get("special_param", {}).get(f), layer=self.ed.current_layer)


# ======================================================================= testo
class TextTool(Tool):
    name = "text"
    label = tr("Testo")

    def cursor(self):
        return QCursor(Qt.IBeamCursor)

    def press(self, e, p):
        if e.button() != Qt.LeftButton:
            return
        hit = self.cv.hit_shape(p)
        if isinstance(hit, TextShape):
            self.ed.select([hit])
            self.cv.edit_text.emit(hit)
            return
        q = self.cv.snap(p)
        d = self.cv.text_defaults
        t = TextShape(tr("Testo"), d["family"], d["size"], layer=self.ed.current_layer,
                      bold=d["bold"], italic=d["italic"], align=d["align"], letter_spacing=d["letter_spacing"],
                      line_spacing=d["line_spacing"], upper=d["upper"], weld=d["weld"], arc=d.get("arc", 0.0))
        t.apply(QTransform.fromTranslate(q.x(), q.y()))
        self.ed.add([t], tr("Testo"))
        self.cv.set_tool("select")
        self.cv.edit_text.emit(t)


# ======================================================================= misura
MEASURE_LINE = "#E8590C"  # arancio scuro: si vede sul piano chiaro e sul legno
MEASURE_HALO = "#1A2233"  # bordo scuro sotto la linea
MEASURE_LABEL_BG = "#1A2233"  # etichetta della misura: testo bianco su fondo scuro, sempre leggibile


class MeasureTool(Tool):
    name = "measure"
    label = tr("Misura")

    def __init__(self, cv):
        super().__init__(cv)
        self.a = None
        self.b = None
        self.info = None
        self.hover = None  # 0.23.10: il lato sotto il mouse (core.lati.Lato), con la sua lunghezza

    def press(self, e, p):
        self.hover = None
        self.a = self.aggancia(p)  # 0.23.11: anche sul bordo (prima solo self.cv.snap)
        self.b = self.a

    def move(self, e, p):
        shift, _, alt = _mods(e)
        trascina = self.a is not None and bool(e.buttons() & Qt.LeftButton)
        # 0.23.11: oltre a nodi, angoli e centri, il bordo e il piede a squadra. Con Maiusc (angoli di 45°) resta
        # l'aggancio di prima: il punto poi si sposta sulla direzione bloccata
        q = p if alt else (self.cv.snap(p) if (trascina and shift) else self.aggancia(p, self.a if trascina else None))
        if trascina:
            if shift:
                dx, dy = q.x() - self.a.x(), q.y() - self.a.y()
                ang = round(math.atan2(dy, dx) / (math.pi / 4)) * (math.pi / 4)
                L = math.hypot(dx, dy)
                q = QPointF(self.a.x() + L * math.cos(ang), self.a.y() + L * math.sin(ang))
            self.b = q
            dx, dy = self.b.x() - self.a.x(), self.b.y() - self.a.y()
            self.cv.status.emit(f"Distanza {math.hypot(dx, dy):.3f} mm   ΔX {dx:+.3f}   ΔY {dy:+.3f}   angolo "
                                f"{math.degrees(math.atan2(dy, dx)):.2f}°")
        else:
            s = self.cv.hit_shape(p)
            prima = self.hover
            self.hover = self.lato_sotto(s, p)
            if self.hover is not None or prima is not None:
                self.cv.viewport().update()
            if s is not None:
                inf = ops.info([s])
                b = s.bounds()
                self.cv.status.emit(
                    (self.testo_lato(self.hover) + "  ·  " if self.hover is not None else "")
                    + tr("{0}  ·  {1:.2f} × {2:.2f} mm  ·  perimetro {3:.2f} mm", s.describe(), b.width(), b.height(), inf['perimeter'])
                    + (tr("  ·  area {0:.1f} mm²", inf['area']) if inf["closed"] else "")
                    + tr("  ·  {0} nodi  ·  ", inf['nodes']) + (tr("chiusa") if not inf["open"] else tr("{0} aperte", inf['open'])))

    def deactivate(self):
        self.hover = None  # cambiando strumento il lato evidenziato non resta sul piano
        super().deactivate()

    # ---------------------------------------------------------------- 0.23.10: lunghezza del lato sotto il mouse
    def lato_sotto(self, s, p):
        """Il lato della forma s più vicino al mouse (entro 6 pixel), oppure None. Le foto non hanno lati."""
        if s is None:
            return None
        from ..core import lati

        paths = []
        for leaf, tf in s.leaves():
            if isinstance(leaf, ImageShape):
                continue
            paths.append(tf.map(leaf.local_path()))
        return lati.lato_vicino(paths, p.x(), p.y(), self.cv.px(6))

    @staticmethod
    def testo_lato(lt):
        if lt.chiuso:
            return tr("circonferenza {0:.2f} mm", lt.lunghezza())
        return tr("lato {0:.2f} mm", lt.lunghezza()) if lt.dritto else tr("curva {0:.2f} mm", lt.lunghezza())

    def key(self, e):
        if e.key() == Qt.Key_Escape:
            self.a = self.b = self.hover = None
            self.cv.set_tool("select")
            return True
        return False

    def _draw_lato(self, p, tf):
        """0.23.10: il lato sotto il mouse ripassato in arancio, con la sua lunghezza accanto."""
        lt = self.hover
        pts = [tf.map(QPointF(x, y)) for x, y in lt.pts]
        if lt.chiuso:
            pts.append(pts[0])
        if len(pts) < 2:
            return
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing, True)
        halo = QColor(MEASURE_HALO)
        halo.setAlpha(200)
        for pen in (_pen(halo, 6.0), _pen(MEASURE_LINE, 3.0)):
            p.setPen(pen)
            for i in range(len(pts) - 1):
                p.drawLine(pts[i], pts[i + 1])
        txt = self.testo_lato(lt)
        f1 = style.ui_font(10, style.QFont.Weight.Bold)
        from PySide6.QtGui import QFontMetricsF

        m1 = QFontMetricsF(f1)
        w, h = m1.horizontalAdvance(txt) + 14, m1.height() + 6
        mid = pts[len(pts) // 2] if not lt.dritto else (pts[0] + pts[-1]) / 2
        box = QRectF(mid.x() + 12, mid.y() - h - 10, w, h)
        vp = QRectF(p.viewport())
        if box.right() > vp.right() - 4:
            box.moveRight(mid.x() - 12)
        if box.top() < vp.top() + 22:
            box.moveTop(mid.y() + 10)
        p.setPen(_pen(MEASURE_LINE, 1.2))
        p.setBrush(QColor(MEASURE_LABEL_BG))
        p.drawRoundedRect(box, 5, 5)
        p.setPen(QColor("#FFFFFF"))
        p.setFont(f1)
        p.drawText(box, Qt.AlignCenter, txt)
        p.restore()

    def draw(self, p, tf):
        if self.hover is not None:
            self._draw_lato(p, tf)
        if self.a is None or self.b is None:
            return
        # 0.17.3: prima giallo chiaro sottile, sul piano chiaro si vedeva appena. Ora linea arancio scuro con un bordo
        # scuro sotto (si legge sul legno chiaro e sulle foto scure) e la misura su un'etichetta piena
        va, vb = tf.map(self.a), tf.map(self.b)
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing, True)
        halo = QColor(MEASURE_HALO)
        halo.setAlpha(200)
        p.setPen(_pen(halo, 4.5))
        p.drawLine(va, vb)
        p.setPen(_pen(MEASURE_LINE, 2.0))
        p.drawLine(va, vb)
        p.setBrush(QColor(MEASURE_LINE))
        p.setPen(_pen(MEASURE_HALO, 1.5))
        for v in (va, vb):
            p.drawEllipse(v, 4, 4)
        dx, dy = self.b.x() - self.a.x(), self.b.y() - self.a.y()
        txt = f"{math.hypot(dx, dy):.2f} mm"
        sub = f"ΔX {dx:+.2f}  ΔY {dy:+.2f}  {math.degrees(math.atan2(dy, dx)):.1f}°"
        f1 = style.ui_font(10, style.QFont.Weight.Bold)
        f2 = style.ui_font(8)
        from PySide6.QtGui import QFontMetricsF

        m1, m2 = QFontMetricsF(f1), QFontMetricsF(f2)
        w = max(m1.horizontalAdvance(txt), m2.horizontalAdvance(sub)) + 14
        h = m1.height() + m2.height() + 8
        # etichetta accanto al centro della linea, dalla parte di sopra, senza coprirla
        mid = (va + vb) / 2
        lx, ly = vb.x() - va.x(), vb.y() - va.y()
        ln = math.hypot(lx, ly) or 1.0
        nx, ny = -ly / ln, lx / ln
        if ny > 0 or (abs(ny) < 1e-6 and nx < 0):
            nx, ny = -nx, -ny
        off = abs(nx) * w / 2 + abs(ny) * h / 2 + 10
        box = QRectF(0, 0, w, h)
        box.moveCenter(QPointF(mid.x() + nx * off, mid.y() + ny * off))
        vp = QRectF(p.viewport())
        if box.top() < vp.top() + 22 or box.left() < vp.left() + 22 or box.right() > vp.right() - 4:
            box.moveCenter(QPointF(mid.x() - nx * off, mid.y() - ny * off))  # vicino al bordo: dall'altra parte
        p.setPen(_pen(MEASURE_LINE, 1.2))
        p.setBrush(QColor(MEASURE_LABEL_BG))
        p.drawRoundedRect(box, 5, 5)
        p.setPen(QColor("#FFFFFF"))
        p.setFont(f1)
        p.drawText(QRectF(box.left() + 7, box.top() + 3, w, m1.height()), Qt.AlignLeft | Qt.AlignVCenter, txt)
        p.setPen(QColor("#D6DEEC"))
        p.setFont(f2)
        p.drawText(QRectF(box.left() + 7, box.top() + 3 + m1.height(), w, m2.height()), Qt.AlignLeft | Qt.AlignVCenter, sub)
        p.restore()


class QuotaTool(Tool):
    """1.0 (Ale, 29/12/2026): il righello con il lucchetto. Due clic (o un trascinamento): il primo oggetto resta
    fermo, il secondo si sposta alla distanza scritta e da lì segue il primo. Prende il posto di «Distanza esatta».
    Da che bordi si misura lo decide ties_ui.quota_fra; il legame e i conti sono in core/ties.py."""

    name = "quota"
    label = tr("Quota (tiene la distanza)")

    def __init__(self, cv):
        super().__init__(cv)
        self.primo = None  # (id dell'oggetto fermo, punto del clic)
        self.b = None  # il mouse
        self.sotto = None  # id dell'oggetto sotto il mouse
        self.giu = None  # dove è sceso il pulsante, per distinguere il trascinamento dal clic

    def azzera(self):
        self.primo = self.sotto = self.giu = None

    def activate(self):
        super().activate()
        self.azzera()
        self.cv.status.emit(tr("Clicca l'oggetto che resta fermo"))

    def deactivate(self):
        self.azzera()
        super().deactivate()

    def _tol(self):
        return max(0.02, self.cv.px(6))

    def _oggetto(self, p, escluso=None):
        from . import ties_ui

        return ties_ui.oggetto_a(self.cv, p, self._tol(), escluso)

    def press(self, e, p):
        if e.button() != Qt.LeftButton:
            return
        q = self.aggancia(p)
        self.b = q
        if self.primo is None:
            s = self._oggetto(q)
            if s is None:
                self.cv.editor.message.emit(tr("Clicca l'oggetto che resta fermo"))
                return
            self.primo, self.giu = (s.id, q), QPointF(e.position())
            self.cv.status.emit(tr("Ora clicca l'oggetto che si sposta"))
            return
        self.giu = None  # secondo clic: la finestra del valore si apre quando il pulsante si alza

    def move(self, e, p):
        self.b = self.aggancia(p)
        s = self._oggetto(self.b, self.primo[0] if self.primo else None)
        self.sotto = s.id if s is not None else None
        self.cv.viewport().update()

    def release(self, e, p):
        giu, self.giu = self.giu, None
        if e.button() != Qt.LeftButton or self.primo is None:
            return
        if giu is not None and (e.position() - giu).manhattanLength() < 6:
            return  # era il primo clic: si aspetta il secondo
        self.secondo(self.aggancia(p))

    def secondo(self, q):
        """Il secondo punto. -> "" se la quota è fatta, altrimenti il motivo (detto anche nella barra di stato)."""
        from . import ties_ui

        ed = self.cv.editor
        ref = ed.doc.find(self.primo[0])
        a = self.primo[1]
        if ref is None or ref not in ed.doc.shapes:  # eliminato o raggruppato nel frattempo
            self.azzera()
            return "ends"
        fol = self._oggetto(q, ref.id)
        if fol is None:
            ed.message.emit(tr("Ora clicca l'oggetto che si sposta"))
            return "ends"
        if fol.locked and not ref.locked:  # quello bloccato resta fermo, in qualunque ordine si clicchi
            ref, fol, a, q = fol, ref, q, a
        self.azzera()
        t = ties_ui.quota_fra(ref, fol, a, q, self._tol())
        why = ties_ui.ties.check_new(ed.doc.shapes, fol, ref, t["axis"]) if t else "same"
        if why:
            ed.message.emit(ties_ui.reason_text(why, fol, ref, t["axis"] if t else ""))
            return why
        d = self.chiedi(t["d"])
        if d is None:
            return "no"
        nomi = fol.describe(), ref.describe()
        why = ed.add_tie(fol, ref, dict(t, d=d))
        ed.message.emit(ties_ui.reason_text(why, fol, ref, t["axis"]) if why else
                        tr("Quota messa: «{0}» segue «{1}». Doppio clic sulla quota per cambiarla.", *nomi))
        self.cv.viewport().update()
        return why

    def chiedi(self, d):
        """La distanza in mm, con quella di adesso già scritta. None = Annulla."""
        from . import ties_ui

        return ties_ui.chiedi_valore(self.cv, d)

    def key(self, e):
        if e.key() == Qt.Key_Escape and self.primo is not None:
            self.azzera()  # il primo Esc lascia il primo oggetto, il secondo torna a Selezione
            self.cv.status.emit(tr("Clicca l'oggetto che resta fermo"))
            self.cv.viewport().update()
            return True
        return super().key(e)

    def draw(self, p, tf):
        from . import ties_ui

        find = self.cv.editor.doc.find
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing, True)
        p.setBrush(Qt.NoBrush)
        for sid, w in ((self.primo[0] if self.primo else None, 2.4), (self.sotto, 1.6)):
            s = find(sid) if sid else None
            if s is not None:
                p.setPen(_pen(ties_ui.TIE_LINE, w))
                p.drawRect(tf.mapRect(s.bounds()).adjusted(-3, -3, 3, 3))
        if self.b is not None:
            v = tf.map(self.b)
            if self.primo is not None:
                p.setPen(_pen(ties_ui.TIE_LINE, 1.6, Qt.DashLine))
                p.drawLine(tf.map(self.primo[1]), v)
            ties_ui.scritta(p, v, tr("Ora clicca l'oggetto che si sposta") if self.primo
                            else tr("Clicca l'oggetto che resta fermo"))
        p.restore()


# ======================================================================= forbici (0.17.16)
TRIM_RED = "#E03131"


class TrimTool(Tool):
    """Forbici: passando sopra una linea si colora di rosso il tratto fra i due incroci più vicini; clic = lo toglie.
    Maiusc = ci si ferma anche agli angoli (nodi). Calcolo in core/trim.py (progetto «forbici-taglia-eccedenze»)."""
    name = "trim"
    label = tr("Forbici")

    def __init__(self, cv):
        super().__init__(cv)
        self.hover = None  # (forma, sottotracciato, u, maiusc, tracciato rosso)
        self._cache = {}  # id(forma) -> Trimmer, finché il documento non cambia
        self._geo = {}

    def cursor(self):
        pm = style.pixmap("trim", "#FFFFFF", 26)
        halo = style.pixmap("trim", "#1B2333", 26)
        from PySide6.QtGui import QPainter, QPixmap

        out = QPixmap(30, 30)
        out.fill(Qt.transparent)
        q = QPainter(out)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):  # bordo scuro: si vede sul piano chiaro e sulle foto
            q.drawPixmap(2 + dx, 2 + dy, halo)
        q.drawPixmap(2, 2, pm)
        q.end()
        return QCursor(out, 15, 6)  # punta delle lame

    def activate(self):
        self._cache = {}
        self._geo = {}  # 0.23.14: geometria delle forme (trim.Geo), buona finché il disegno non cambia
        self.hover = None
        try:
            self.ed.changed.connect(self._invalidate)
            self.ed.live.connect(self._invalidate)
            self.ed.plates_changed.connect(self._invalidate)
        except Exception:  # noqa: BLE001
            pass
        self.cv.status.emit(self._hint())

    def deactivate(self):
        for sig in (self.ed.changed, self.ed.live, self.ed.plates_changed):
            try:
                sig.disconnect(self._invalidate)
            except Exception:  # noqa: BLE001
                pass
        self.hover = None
        self._cache = {}
        self._geo = {}

    def _invalidate(self, *_):
        self._cache = {}
        self._geo = {}
        self.hover = None

    @staticmethod
    def _hint():
        return tr("Forbici: passa sopra una linea, il tratto fra due incroci diventa rosso; clic = lo togli. "
                  "Ctrl+clic = lo metti sul livello attivo. Maiusc = fermati anche agli angoli. Esc = Selezione")

    def trimmer(self, shape):
        from ..core import trim

        t = self._cache.get(id(shape))
        if t is None or t.shape is not shape:
            t = trim.Trimmer(self.ed.doc, shape, self._geo)
            self._cache[id(shape)] = t
        return t

    def find(self, p, shift=False):
        """Aggiorna e ritorna il tratto sotto il punto p (mm sul piano), o None con il motivo nella barra di stato."""
        from ..core import trim

        self.hover = None
        hit = trim.nearest(self.ed.doc, (p.x(), p.y()), self.cv.px(6), self._geo)
        if hit is None:
            self.cv.status.emit(self._hint())
            return None
        s, si, u, _d = hit
        why = trim.target_ok(self.ed.doc, s)
        if why:
            self.cv.status.emit({"group": tr("È un gruppo: separalo prima (Disponi → Separa) per tagliarne le linee"),
                                 "locked": tr("Forma bloccata: sbloccala per tagliarla"),
                                 }.get(why, self._hint()))
            return None
        T = self.trimmer(s)
        lo, hi = T.piece(si, u, shift)
        sub = T.piece_subpath(si, lo, hi)
        if sub is None:
            return None
        self.hover = (s, si, u, shift, nodes.to_path([sub]))
        self.cv.status.emit(tr("Clic: togli il tratto rosso") if T.cuts[si] or shift else
                            tr("Nessun incrocio su questa linea: con un clic si toglie tutta"))
        return self.hover

    def move(self, e, p):
        shift, _, _ = _mods(e)
        self.find(p, shift)

    def press(self, e, p):
        if e.button() != Qt.LeftButton:
            return
        shift, ctrl, _ = _mods(e)
        h = self.find(p, shift)
        if h is None:
            return
        s, si, u, corners, _path = h
        T = self.trimmer(s)
        tenuto = None
        if ctrl:  # 0.25.1 (rapporto 058A): il tratto non si toglie, passa sul livello attivo
            if s.layer == self.ed.current_layer:
                self.cv.status.emit(tr("Il tratto è già sul livello attivo: scegli prima un altro livello, poi Ctrl+clic"))
                return
            tenuto = T.piece_subpath(si, *T.piece(si, u, corners))
        self.ed.trim_shape(s, T.remaining(si, u, corners), tenuto)
        self.hover = None
        self.find(p, shift)  # il tratto successivo sotto il mouse

    def draw(self, p, tf):
        if not self.hover:
            return
        path = tf.map(self.hover[4])
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing, True)
        p.setBrush(Qt.NoBrush)
        halo = QColor("#FFFFFF")
        halo.setAlpha(210)
        p.setPen(_pen(halo, 6))
        p.drawPath(path)
        p.setPen(_pen(TRIM_RED, 3))
        p.drawPath(path)
        p.restore()


# ======================================================================= posiziona laser
class ZoneTool(ShapeTool):
    """0.23.9: disegna una zona vietata alla testa (rettangolo; con Maiusc un quadrato, che con l'opzione «rotonda»
    diventa un cerchio). Non crea una forma: la finestra principale apre le zone vietate con quella nuova."""
    name = "zone"
    label = tr("Zona vietata")

    def release(self, e, p):
        if self.a is None:
            return
        shift, ctrl, _ = _mods(e)
        r = self._rect(shift, ctrl)
        self.a = self.b = None
        if r.width() < self.cv.px(4) and r.height() < self.cv.px(4):
            r = QRectF(r.left() - 10, r.top() - 10, 20, 20)  # clic semplice: zona da 20 mm attorno al punto
        forma = self.cv.tool_options.get("zone_shape", "rett")
        self.cv.tool_done()
        self.cv.zone_drawn.emit(r, forma)

    def make(self, r):
        from ..core.document import EllipseShape

        if self.cv.tool_options.get("zone_shape", "rett") == "cerchio":
            d = max(r.width(), r.height(), 0.01)
            return EllipseShape(d, d, layer=self.ed.current_layer)
        return RectShape(max(r.width(), 0.01), max(r.height(), 0.01), 0.0, layer=self.ed.current_layer)

    def draw(self, p, tf):
        if self.a is None:
            return
        from PySide6.QtWidgets import QApplication

        mods = QApplication.keyboardModifiers()
        r = self._rect(bool(mods & Qt.ShiftModifier), bool(mods & Qt.ControlModifier))
        s = self.make(r)
        s.apply(QTransform.fromTranslate(r.left(), r.top()))
        p.setPen(_pen("#E03131", 1.6))
        p.setBrush(Qt.NoBrush)
        p.drawPath(tf.map(s.path()))


class PositionTool(Tool):
    name = "position"
    label = tr("Posiziona laser")

    def press(self, e, p):
        if e.button() == Qt.LeftButton:
            q = self.cv.snap(p)
            self.cv.goto_requested.emit(q.x(), q.y())


# ======================================================================= deforma (0.20.9)
class DeformTool(Tool):
    """Deforma la selezione con 4 punti (prospettiva) o con 16 punti (griglia 4 × 4): si trascinano le maniglie,
    Invio o doppio clic applica, Esc annulla. Il calcolo è in core/warp.py."""
    name = "deform"
    label = tr("Deforma")
    HANDLE_PX = 7

    def __init__(self, cv):
        super().__init__(cv)
        self._reset()

    def _reset(self):
        self.mode = None  # "persp" | "grid"
        self.sources = []  # forme di partenza (di primo livello)
        self.box = None  # (x0, y0, x1, y1)
        self.pts = []  # punti di controllo [[x, y], …]: 4 (angoli, antiorari dal basso a sinistra) o 16 (righe)
        self.drag = None
        self._lines = []  # anteprima: [(N×2, chiuso)] appiattiti di partenza
        self.preview = []  # anteprima deformata: [QPainterPath]
        self.problem = None

    def cursor(self):
        return QCursor(Qt.PointingHandCursor)

    def start(self, mode):
        """Prepara la deformazione della selezione. -> None se va, altrimenti il motivo (testo)."""
        from ..core import warp

        sel = list(self.ed.editable())
        if not sel:
            return tr("Seleziona prima il disegno da deformare")
        if any(isinstance(leaf, ImageShape) for s in sel for leaf, _ in s.leaves()):
            return tr("Le foto non si deformano: togli la foto dalla selezione")
        b = ops.union_bounds(sel)
        if b.width() < 1e-3 or b.height() < 1e-3:
            return tr("Il disegno è una linea dritta: non c'è niente da deformare in due direzioni")
        self._reset()
        self.mode = "grid" if mode == "grid" else "persp"
        self.sources = sel
        self.box = (b.left(), b.top(), b.right(), b.bottom())
        self.pts = [list(p) for p in (warp.corners(self.box) if self.mode == "persp" else
                                      [q for row in warp.grid(self.box) for q in row])]
        step = warp.grid_step(self.box) * 4 if self.mode == "grid" else None
        self._lines = [warp.polylines(path, warp.PREVIEW_TOL, step) for path in self._world_paths()]
        self._update_preview()
        self.cv.set_tool("deform")
        return None

    def _world_paths(self):
        out = []
        for s in self.sources:
            for leaf, tf in s.leaves():
                out.append(tf.map(leaf.local_path()))
        return out

    def fn(self):
        """La funzione della deformazione attuale, o None (con self.problem) se i punti non vanno."""
        from ..core import warp

        x0, y0, x1, y1 = self.box
        if self.mode == "persp":
            self.problem = warp.quad_problem(self.pts, (x1 - x0) * (y1 - y0))
            if self.problem:
                return None
            try:
                return warp.perspective_fn(self.box, self.pts)
            except ValueError:
                self.problem = "flat"
                return None
        self.problem = warp.grid_problem(self.pts)
        if self.problem:
            return None
        return warp.grid_fn(self.box, [self.pts[r * 4:(r + 1) * 4] for r in range(4)])

    def _update_preview(self):
        import numpy as np

        f = self.fn()
        self.preview = []
        if f is None:
            return
        for lines in self._lines:
            for pts, closed in lines:
                q = f(pts)
                if not np.all(np.isfinite(q)):
                    continue
                pp = QPainterPath(QPointF(float(q[0, 0]), float(q[0, 1])))
                for x, y in q[1:]:
                    pp.lineTo(float(x), float(y))
                if closed:
                    pp.closeSubpath()
                self.preview.append(pp)

    def set_point(self, i, x, y):
        """Sposta il punto di controllo i (per le prove e per i comandi). -> True se la deformazione è valida."""
        self.pts[i] = [float(x), float(y)]
        self._update_preview()
        return self.problem is None

    def apply(self):
        """Sostituisce la selezione con il disegno deformato (un'azione sola di Annulla). -> le forme nuove o None."""
        from ..core import warp

        f = self.fn()
        if f is None:
            self.cv.status.emit(self.problem_text())
            return None
        step = warp.grid_step(self.box) if self.mode == "grid" else None
        made = []
        for s in self.sources:
            leaves = []
            for leaf, tf in s.leaves():
                path = warp.apply(tf.map(leaf.local_path()), f, warp.FLAT_TOL, step)
                if path.isEmpty():
                    continue
                ps = PathShape(path, layer=leaf.layer)
                ps.hidden = leaf.hidden
                leaves.append(ps)
            if not leaves:
                continue
            made.append(leaves[0] if len(leaves) == 1 and s.kind != "group" else GroupShape(leaves, layer=s.layer))
        if not made:
            return None
        self.ed.replace(self.sources, made, tr("Deforma (4 punti)") if self.mode == "persp" else tr("Deforma (16 punti)"))
        self._reset()
        self.cv.set_tool("select")
        return made

    def problem_text(self):
        return {"cross": tr("I lati si incrociano o un angolo rientra: sposta i punti in modo che il contorno resti "
                            "senza nodi"),
                "flat": tr("Il contorno è troppo schiacciato: allarga i punti")}.get(self.problem, "")

    def deactivate(self):
        self._reset()

    def _handles_view(self, tf):
        return [tf.map(QPointF(x, y)) for x, y in self.pts]

    def _hit(self, view_pt, tf):
        best, idx = None, None
        for i, h in enumerate(self._handles_view(tf)):
            d = math.hypot(h.x() - view_pt.x(), h.y() - view_pt.y())
            if d <= self.HANDLE_PX + 2 and (best is None or d < best):
                best, idx = d, i
        return idx

    def press(self, e, p):
        if not self.pts:
            return
        tf = self.cv.bed_to_view_tf()
        i = self._hit(tf.map(p), tf)
        if i is not None and e.button() == Qt.LeftButton:
            self.drag = i

    def move(self, e, p):
        if self.drag is None:
            return
        q = self._snap(e, p, frozenset(s.id for s in self.sources))
        self.set_point(self.drag, q.x(), q.y())

    def release(self, e, p):
        if self.drag is not None:
            self.drag = None
            if self.problem:
                self.cv.status.emit(self.problem_text())

    def double_click(self, e, p):
        if self.pts:
            self.apply()

    def wants_key(self, e):
        return e.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter)

    def key(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.apply()
            return True
        if e.key() == Qt.Key_Escape:
            self._reset()
            self.cv.set_tool("select")
            return True
        return False

    def draw(self, p, tf):
        if not self.pts:
            return
        ok = self.problem is None
        p.setBrush(Qt.NoBrush)
        pen = QPen(QColor(C["accent_hi"] if ok else "#E03131"), 1.4)
        pen.setCosmetic(True)
        p.setPen(pen)
        for pp in self.preview:
            p.drawPath(tf.map(pp))
        cage = QPen(QColor("#FFD43B"), 1.0, Qt.DashLine)
        cage.setCosmetic(True)
        p.setPen(cage)
        hv = self._handles_view(tf)
        if self.mode == "persp":
            for i in range(4):
                p.drawLine(hv[i], hv[(i + 1) % 4])
        else:
            for r in range(4):
                for c in range(4):
                    if c < 3:
                        p.drawLine(hv[r * 4 + c], hv[r * 4 + c + 1])
                    if r < 3:
                        p.drawLine(hv[r * 4 + c], hv[(r + 1) * 4 + c])
        p.setPen(QPen(QColor("#1C1C1C"), 1))
        p.setBrush(QColor("#FFD43B"))
        k = self.HANDLE_PX / 2.0
        for i, h in enumerate(hv):
            p.drawRect(QRectF(h.x() - k, h.y() - k, 2 * k, 2 * k))


def make_tools(cv):
    return {t.name: t(cv) for t in (SelectTool, NodeTool, TrimTool, PenTool, FreehandTool, RectTool, EllipseTool, PolygonTool, StarTool,
                                     SpecialTool, TextTool, MeasureTool, QuotaTool, PositionTool, DeformTool,
                                     ZoneTool)}
