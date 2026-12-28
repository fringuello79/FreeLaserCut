# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Controllore dell'editor: documento, selezione, cronologia (annulla/ripeti), appunti, operazioni.

Tela e pannelli non modificano mai il documento direttamente: passano da qui,
così ogni modifica è annullabile e tutte le viste restano sincronizzate.
"""
import json

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QGuiApplication, QTransform
from PySide6.QtCore import QMimeData

from ..core import geom, ops, ties
from ..core.document import Document, GroupShape, ImageShape, PathShape, TextShape, renew_ids, shape_from_dict
from freelasercut.i18n import tr  # noqa: E402

MIME = "application/x-freelasercut-shapes"
_APPUNTI_A_FINE = []  # 0.23.3: vedi _svuota_appunti


def _svuota_appunti():
    """0.23.3: alla fine del processo (atexit, con Python ancora in piedi) toglie dagli appunti le forme copiate da qui.
    Gli appunti di Qt prendono il QMimeData creato in Python e lo cancellano solo nei distruttori statici di Qt, dopo la
    fine dell'interprete: il collegamento di PySide a quell'oggetto chiamava allora Python già chiuso e il processo
    finiva con un errore di segmentazione (prove: test_v230_distanze_fisse, che copia e incolla). Il programma vero
    esce con os._exit (app.finish_exit), che non esegue né atexit né i distruttori: lì non cambia niente."""
    try:
        app = QGuiApplication.instance()
        if app is None:
            return
        cb = QGuiApplication.clipboard()
        md = cb.mimeData()
        if md is not None and md.hasFormat(MIME):
            cb.clear()
    except Exception:  # noqa: BLE001 — a fine processo non deve fermare niente
        pass
TOOL_LAYER = 30  # livello strumenti: mai inciso (guide, contorni del materiale)


class Editor(QObject):
    changed = Signal()  # il documento è cambiato (forme o livelli)
    live = Signal()  # anteprima durante un trascinamento (solo la tela si aggiorna)
    selection_changed = Signal()
    history_changed = Signal()
    plates_changed = Signal()  # piano attivo cambiato, piano aggiunto, tolto o rinominato
    layer_assigned = Signal(int)  # 0.20.5: livello appena dato alla selezione (o scelto per i prossimi disegni)
    message = Signal(str)

    MAX_HISTORY = 300

    def __init__(self, doc=None):
        super().__init__()
        self.doc = doc or Document()
        self.selection = []  # forme di primo livello, ultima = più recente
        self._first_id = None  # 0.23.6: id della prima forma scelta con un clic (vedi first_selected)
        self.current_layer = 1
        self._hist = {}  # piano (uid) -> (annulla, ripeti): ogni piano ha la sua cronologia
        self._pending = None
        self.dirty = False
        self.clipboard = None
        # 0.23.12 (riesame, N10b): quello che finisce su un livello nascosto esce dalla selezione, da qualunque strada
        self.changed.connect(self._drop_unseen)

    # ================================================================ cronologia
    def _stacks(self):
        return self._hist.setdefault(self.doc.plate.uid, ([], []))

    @property
    def undo_stack(self):
        return self._stacks()[0]

    @property
    def redo_stack(self):
        return self._stacks()[1]

    def _push(self, entry):
        self.undo_stack.append(entry)
        if len(self.undo_stack) > self.MAX_HISTORY:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self.dirty = True
        self.history_changed.emit()
        self.changed.emit()

    def merge_last(self, label):
        """0.25.0: gli ultimi due passi con questo nome diventano uno solo (freccia tenuta premuta sui nodi)."""
        st = self.undo_stack
        if self._pending is None and len(st) >= 2 and st[-1][0] == st[-2][0] == label and st[-2][3] == st[-1][1]:
            last = st.pop()
            st[-1] = st[-1][:3] + last[3:]
            self.history_changed.emit()
            return True
        return False

    def begin(self, label):
        if self._pending is None:
            self._pending = (label, self.doc.snapshot(), [s.id for s in self.selection])

    def commit(self):
        if self._pending is None:
            return
        label, before, sel_before = self._pending
        self._pending = None
        self.solve_ties(final=True)  # 0.23.0: chi ha una distanza fissa segue, nello stesso passo di Annulla
        after = self.doc.snapshot()
        if after == before:
            return
        self._push((label, before, sel_before, after, [s.id for s in self.selection]))

    def cancel(self):
        if self._pending is None:
            return
        _, before, sel = self._pending
        self._pending = None
        self.doc.restore(before)
        self._reselect(sel)
        self.changed.emit()

    def preview_changed(self):
        """Durante un trascinamento: aggiorna la tela senza registrare nella cronologia."""
        self.solve_ties()  # 0.23.0: chi segue si sposta dal vivo
        self.live.emit()

    # ================================================================ 0.23.0: distanze fisse (in prova)
    def solve_ties(self, final=False):
        """Sposta le forme che seguono una distanza fissa (core/ties.py). final: a fine modifica, con gli avvisi.
        -> (ids spostati, ids bloccati che non la rispettano, ids nei giri)."""
        shapes = self.doc.shapes
        if not any(getattr(s, "ties", None) for s in shapes):
            return [], [], []

        def tr_(sh, dx, dy):
            sh.apply(QTransform.fromTranslate(dx, dy))

        moved, stuck, cyc = ties.solve(shapes, tr_)
        if final:
            sel = {s.id for s in self.selection}
            by = {s.id: s for s in shapes}
            pulled = [i for i in moved if i in sel and not sel.issuperset(ties.ancestors(shapes, i))]
            if stuck:
                self.message.emit(tr("Distanza fissa non rispettata: «{0}» è bloccata", by[stuck[0]].describe()))
            elif pulled:
                self.message.emit(tr("«{0}» ha una distanza fissa: segue il suo riferimento (doppio clic sulla quota "
                                     "per cambiarla)", by[pulled[0]].describe()))
        return moved, stuck, cyc

    def ties_of(self, shape):
        """Legami accesi di una forma con il riferimento presente sul piano."""
        return ties.active(self.doc.shapes).get(shape.id, [])

    def add_tie(self, follower, ref, tie):
        """Aggiunge una distanza fissa (un passo di Annulla). -> "" se fatto, altrimenti il motivo del rifiuto."""
        why = ties.check_new(self.doc.shapes, follower, ref, tie["axis"]) if tie else "same"
        if why:
            return why
        self.begin(tr("Distanza fissa"))
        ties.add(follower, tie)
        self.commit()
        return ""

    def set_tie_distance(self, follower, index, d):
        """Nuovo valore di una distanza fissa (doppio clic sulla quota): chi segue si sposta."""
        if not (0 <= index < len(follower.ties)):
            return
        self.begin(tr("Cambia la distanza fissa"))
        follower.ties[index] = dict(follower.ties[index], d=max(0.0, min(ties.D_MAX, float(d))))
        self.commit()

    def set_tie_on(self, follower, index, on):
        """Spegne o riaccende una distanza fissa: spenta resta salvata ma non guida. Riaccendendo si ricontrolla
        (nel frattempo può essere nato un giro o un altro legame sullo stesso asse). -> "" se fatto, o il motivo."""
        if not (0 <= index < len(follower.ties)):
            return "same"
        t = dict(follower.ties[index])
        if on:
            ref = self.doc.find(t["ref"])
            if ref is not None:
                why = ties.check_new(self.doc.shapes, follower, ref, t["axis"])
                if why:
                    return why
            t.pop("on", None)
        else:
            t["on"] = False
        self.begin(tr("Riaccendi la distanza fissa") if on else tr("Spegni la distanza fissa"))
        follower.ties[index] = t
        self.commit()
        return ""

    def remove_ties(self, shapes=None, index=None):
        """Toglie le distanze fisse delle forme (o la sola index della prima). -> quante tolte."""
        shapes = self.selection if shapes is None else shapes
        n = sum(len(getattr(s, "ties", None) or ()) for s in shapes) if index is None else 1
        if not n:
            return 0
        self.begin(tr("Togli la distanza fissa"))
        if index is None:
            for s in shapes:
                s.ties = []
        else:
            shapes[0].ties = [t for k, t in enumerate(shapes[0].ties) if k != index]
        self.commit()
        return n

    def _reselect(self, ids):
        by = {s.id: s for s in self.doc.shapes}
        self.selection = self.seen([by[i] for i in ids if i in by])
        self.selection_changed.emit()

    # ================================================================ livelli nascosti (0.23.12, N10b)
    # Regola unica: quello che sta su un livello nascosto non si seleziona in nessun modo (clic, rettangolo, Seleziona
    # tutto, Inverti, Seleziona speciale, elenco Livelli, comandi da fuori), quindi Elimina e Sposta non lo toccano.
    # Un gruppo è un oggetto solo: si seleziona dalle parti che si vedono; se non se ne vede nessuna, non si seleziona.
    def hidden_layers(self):
        """Indici dei livelli nascosti (insieme vuoto = caso normale: nessun controllo in più)."""
        return {k for k, cs in self.doc.layers.items() if not cs.show}

    @staticmethod
    def _leaf_layers(s):
        if isinstance(s, GroupShape):
            for c in s.children:
                yield from Editor._leaf_layers(c)
        elif not s.hidden:
            yield s.layer

    def on_shown_layer(self, s, off=None):
        """La forma ha almeno una parte su un livello che si vede? (off: hidden_layers() già calcolato)"""
        off = self.hidden_layers() if off is None else off
        if not off:
            return True
        if not isinstance(s, GroupShape):
            return s.layer not in off
        empty = True
        for k in self._leaf_layers(s):
            empty = False
            if k not in off:
                return True
        return empty

    def partly_unseen(self, s, off=None):
        """Gruppo che si vede solo in parte: ha forme anche su livelli nascosti."""
        off = self.hidden_layers() if off is None else off
        return bool(off) and isinstance(s, GroupShape) and any(k in off for k in self._leaf_layers(s))

    def seen(self, shapes):
        """Le forme dell'elenco che si possono selezionare (quelle dei livelli nascosti restano fuori)."""
        off = self.hidden_layers()
        return list(shapes) if not off else [s for s in shapes if self.on_shown_layer(s, off)]

    def _drop_unseen(self):
        if not self.selection:
            return
        keep = self.seen(self.selection)
        if len(keep) != len(self.selection):
            self.selection = keep
            self.selection_changed.emit()

    def _cross_plate(self, after):
        """Un passo «sposta su un altro piano»: la cronologia del piano di arrivo non vale più (le sue istantanee
        non sanno delle forme arrivate o ripartite), quindi riparte da qui. -> uid del piano di arrivo o None."""
        mv = after.get("moved")
        if mv:
            self._hist.pop(mv["plate"], None)
        return mv["plate"] if mv else None

    def _move_blocked(self, after):
        """Annullare uno spostamento si può solo se le forme sono ancora sul piano di arrivo come sono arrivate
        (non raggruppate né eliminate là): altrimenti tornerebbero qui e resterebbero anche là."""
        mv = after.get("moved")
        i = self.doc.plate_index(mv["plate"]) if mv else None
        if i is None:
            return False
        there = {s.id for s in self.doc.plates[i].shapes}
        return any(d["id"] not in there for d in mv["shapes"])

    def undo(self):
        if not self.undo_stack:
            return
        if self._move_blocked(self.undo_stack[-1][3]):
            self.undo_stack.clear()  # anche i passi prima: rimetterebbero qui le forme che ora sono di là
            self.redo_stack.clear()
            self.history_changed.emit()
            self.message.emit(tr("Lo spostamento su un altro piano non si può più annullare: gli oggetti sono stati "
                                 "cambiati là. Riportali qui con «Sposta la selezione su un altro piano»."))
            return
        label, before, sel_before, after, sel_after = self.undo_stack.pop()
        self.redo_stack.append((label, before, sel_before, after, sel_after))
        self._restore_order(before, after)
        after["_kept"] = self.doc.restore_step(before, after)  # livelli non toccati: neanche il ripeti li tocca
        self._cross_plate(after)
        self._reselect(sel_before)
        self.dirty = True
        self.history_changed.emit()
        self.changed.emit()
        self.message.emit(f"Annullato: {label}")

    def redo(self):
        if not self.redo_stack:
            return
        label, before, sel_before, after, sel_after = self.redo_stack.pop()
        self.undo_stack.append((label, before, sel_before, after, sel_after))
        self._restore_order(after, before)
        self.doc.restore_step(after, before, after.pop("_kept", ()))
        self._cross_plate(after)
        self._reselect(sel_after)
        self.dirty = True
        self.history_changed.emit()
        self.changed.emit()
        self.message.emit(f"Ripetuto: {label}")

    def undo_label(self):
        return self.undo_stack[-1][0] if self.undo_stack else ""

    def redo_label(self):
        return self.redo_stack[-1][0] if self.redo_stack else ""

    def run(self, label, fn, *a, **k):
        """Esegue fn come un'unica azione annullabile."""
        self.begin(label)
        try:
            res = fn(*a, **k)
        except Exception:
            self.cancel()
            raise
        self.commit()
        return res

    # ================================================================ documento
    def set_document(self, doc):
        self._pending = None
        self.doc = doc
        self.selection = []
        self._hist = {}
        self.dirty = False
        self.history_changed.emit()
        self.selection_changed.emit()
        self.plates_changed.emit()
        self.changed.emit()

    # ================================================================ piani di lavoro
    def set_plate(self, i):
        """Rende attivo il piano i: si vede, si modifica e si incide quello; gli altri restano in grigio."""
        if not 0 <= i < len(self.doc.plates) or i == self.doc.current:
            return False
        from PySide6.QtWidgets import QApplication

        if QApplication.mouseButtons() != Qt.NoButton and self._pending is not None:
            return False  # a metà di un trascinamento sulla tela (Ctrl+PagGiù col mouse premuto): si finisce prima
        self.commit()  # un'azione a metà resta sul piano dove è cominciata
        self.doc.current = i
        self.selection = []
        self.selection_changed.emit()
        self.history_changed.emit()
        self.plates_changed.emit()
        self.changed.emit()
        return True

    def add_plate(self):
        i = self.doc.add_plate()
        self.dirty = True
        self.set_plate(i)
        self.history_changed.emit()  # il titolo mostra le modifiche non salvate
        self.message.emit(tr("Nuovo piano di lavoro: {0}. Macchina e livelli sono gli stessi degli altri piani.",
                             self.doc.plate_name(i)))
        return i

    def remove_plate(self, i):
        if not 0 <= i < len(self.doc.plates) or len(self.doc.plates) < 2:
            return False
        self.commit()
        uid = self.doc.plates[i].uid
        was = self.doc.current
        self.doc.remove_plate(i)
        self._hist.pop(uid, None)
        self.dirty = True
        if i == was:
            self.selection = []
            self.selection_changed.emit()
        self.history_changed.emit()
        self.plates_changed.emit()
        self.changed.emit()
        return True

    def rename_plate(self, i, name):
        name = (name or "").strip()
        if not 0 <= i < len(self.doc.plates) or name == self.doc.plates[i].name:
            return
        self.doc.plates[i].name = "" if name == tr("Piano {0}", i + 1) else name
        self.dirty = True
        self.history_changed.emit()
        self.plates_changed.emit()

    def move_plate(self, i, j):
        """0.25.0: il piano i va al posto j (linguetta trascinata o piano trascinato nella vista d'insieme). Un passo di
        Annulla. Il disegno non cambia: niente segnale «changed», così il lavoro preparato o in corso resta valido."""
        n = len(self.doc.plates)
        if not (0 <= i < n and 0 <= j < n) or i == j:
            return False
        self.commit()
        nome = self.doc.plate_name(i)
        prima = self._plate_order()
        before = self.doc.snapshot()
        self.doc.move_plate(i, j)
        after = dict(before)
        before["order"], after["order"] = prima, self._plate_order()
        sel = [s.id for s in self.selection]
        self.undo_stack.append((tr("Sposta «{0}»", nome), before, sel, after, sel))
        self.redo_stack.clear()
        self.dirty = True
        self.history_changed.emit()
        self.plates_changed.emit()
        return True

    def _plate_order(self):
        return [p.uid for p in self.doc.plates], {p.uid: p.name for p in self.doc.plates}

    def _restore_order(self, side, other):
        if side.get("order"):
            self.doc.order_plates(*side["order"], da=other["order"][1])
            self.plates_changed.emit()

    def duplicate_plate(self, i):
        """Un piano nuovo, in fondo, con una copia degli oggetti del piano i (nelle stesse posizioni)."""
        if not 0 <= i < len(self.doc.plates):
            return None
        self.commit()
        src = self.doc.plates[i]
        copies = []
        for s in src.shapes:
            copies.append(renew_ids(shape_from_dict(s.to_dict(), self.doc.images)))
        # 0.23.0: le distanze fisse fra le forme del piano passano alle copie, ricollegate fra loro
        idmap = {s.id: c.id for s, c in zip(src.shapes, copies)}
        for s, c in zip(src.shapes, copies):
            c.ties = [ties.clean_one(dict(t, ref=idmap[t["ref"]])) for t in (s.ties or ()) if t["ref"] in idmap]
        from ..core.document import Plate

        self.doc.plates.append(Plate(copies, tr("{0} (copia)", self.doc.plate_name(i))))
        k = len(self.doc.plates) - 1  # in fondo: gli altri piani tengono il loro numero
        self.dirty = True
        self.plates_changed.emit()
        self.set_plate(k)
        self.history_changed.emit()
        return k

    def move_to_plate(self, shapes, i):
        """Sposta le forme (di primo livello, del piano attivo) sul piano i, nella stessa posizione. Si annulla
        dal piano di partenza: le forme tornano qui e spariscono dall'altro."""
        here = {id(s) for s in self.doc.shapes}
        shapes = [s for s in shapes if id(s) in here]
        if not shapes or not 0 <= i < len(self.doc.plates) or i == self.doc.current:
            return 0
        self.commit()
        name = self.doc.plate_name(i)
        before = self.doc.snapshot()
        sel_before = [s.id for s in self.selection]
        moved = [s.to_dict() for s in shapes]
        self.doc.remove(shapes)
        self.doc.plates[i].shapes.extend(shapes)
        after = self.doc.snapshot()
        after["moved"] = {"plate": self.doc.plates[i].uid, "shapes": moved}
        self._cross_plate(after)
        self.selection = []
        self._push((tr("Sposta su «{0}»", name), before, sel_before, after, []))
        self.selection_changed.emit()
        self.message.emit(tr("{0} oggetti spostati su «{1}»", len(shapes), name))
        return len(shapes)

    # ================================================================ selezione
    def select(self, shapes, mode="replace"):
        shapes = [s for s in shapes if s is not None]
        off = self.hidden_layers()
        if off:  # 0.23.12 (N10b): i livelli nascosti non si selezionano
            shapes = [s for s in shapes if self.on_shown_layer(s, off)]
        was_first, was_empty = self.first_selected() is not None, not self.selection
        self._select(shapes, mode)
        if off and mode in ("replace", "add", "toggle") and any(self.partly_unseen(s, off) for s in shapes
                                                                 if s in self.selection):
            self.message.emit(tr("Questo gruppo ha anche forme su livelli nascosti: si spostano e si cancellano "
                                 "insieme al gruppo."))
        # 0.23.6 (Schivo): la prima forma scelta dalla persona, quella che in Allinea resta ferma. Vale quando la
        # selezione parte da una forma sola (un clic) e poi cresce; un riquadro o «Seleziona tutto» non hanno un ordine
        if mode == "replace" or was_empty:
            self._first_id = self.selection[0].id if len(self.selection) == 1 else None
        else:
            self._first_id = self.selection[0].id if was_first and self.selection else None
        self.selection_changed.emit()

    def first_selected(self):
        """La forma scelta per prima, se la selezione è nata da un clic (0.23.6); altrimenti None. Si controlla sulla
        selezione di adesso: i comandi che la cambiano per conto loro (Incolla, Separa…) la fanno decadere."""
        sel = self.selection
        return sel[0] if sel and self._first_id is not None and sel[0].id == self._first_id else None

    def _select(self, shapes, mode):
        if mode == "replace":
            self.selection = list(shapes)
        elif mode == "add":
            for s in shapes:
                if s not in self.selection:
                    self.selection.append(s)
        elif mode == "toggle":
            for s in shapes:
                if s in self.selection:
                    self.selection.remove(s)
                else:
                    self.selection.append(s)
        elif mode == "remove":
            self.selection = [s for s in self.selection if s not in shapes]

    def clear_selection(self):
        if self.selection:
            self.selection = []
            self.selection_changed.emit()

    def select_all(self):
        self.select([s for s in self.doc.shapes if not s.hidden and not s.locked])

    def invert_selection(self):
        self.select([s for s in self.doc.shapes if s not in self.selection and not s.hidden and not s.locked])

    def select_open(self, only_fill=False):
        res = []
        for s in self.doc.shapes:
            if isinstance(s, (ImageShape,)) or s.hidden:
                continue
            if only_fill and self.doc.layer(s.layer).mode not in ("fill", "offset_fill"):
                continue
            if not s.closed():
                res.append(s)
        res = self.seen(res)
        self.select(res)
        self.message.emit(f"{len(res)} forme aperte" + (tr(" su livelli di riempimento") if only_fill else ""))

    def select_layer(self, index):
        cs = self.doc.layers.get(index)
        if cs is not None and not cs.show:
            # 0.23.12 (N10b): prima selezionava forme che non si vedono (e un Canc le toglieva)
            self.select([])
            self.message.emit(tr("Il livello {0} è nascosto: rendilo visibile per selezionare le sue forme.",
                                 f"C{int(index):02d}"))
            return
        self.select([s for s in self.doc.shapes if s.layer == index and not s.hidden])

    def select_contained(self):
        if not self.selection:
            return
        cont = ops.contained_in(self.selection[-1], self.doc.shapes)
        self.select(cont, "add")

    def editable(self):
        return [s for s in self.selection if not s.locked]

    def selection_bounds(self):
        return ops.union_bounds(self.selection) if self.selection else QRectF()

    # ================================================================ forme
    def add(self, shapes, label=tr("Aggiungi"), select=True):
        shapes = shapes if isinstance(shapes, list) else [shapes]

        moved = []
        shown = []

        def do():
            for s in shapes:
                self.doc.add(s)
            moved[:] = self.doc.keep_photos_apart(shapes, TOOL_LAYER)
            shown[:] = self._show_layers_of(shapes)
            if select:
                self.selection = list(shapes)
        self.run(label, do)
        if select:
            self.selection_changed.emit()
        self._tell_moved(moved)
        if shown:
            # 0.23.11 (Ale, 4/12): una forma nuova su un livello nascosto si vedeva solo finché era selezionata, poi
            # spariva dal piano (e con un clic non si ritrovava più)
            self.message.emit(tr("Il livello {0} era nascosto: ora si vede, altrimenti quello che hai appena aggiunto "
                                 "sparirebbe dal piano.", ", ".join(shown)))
        return shapes

    def import_project(self, src, at=None, bed=None, label=None):
        """0.23.12 (Francesco): le forme di un altro progetto (`src`, appena letto da un file) dentro questo, con i
        loro livelli e parametri, in un'unica azione annullabile. Vedi `document.import_plan` per le regole.
        at: punto del piano su cui centrarle (trascinamento); bed: (larghezza, altezza) del piano, per riportare al
        centro quello che cadrebbe fuori. -> il piano dell'importazione (document.import_plan), con in più «shown»."""
        from ..core.document import import_plan

        plan = import_plan(self.doc, src)
        shapes = plan["shapes"]
        if not shapes:
            return plan
        b = ops.union_bounds(shapes)
        dx = dy = 0.0
        if at is not None:
            dx, dy = at.x() - b.center().x(), at.y() - b.center().y()
        elif bed is not None and not (b.left() >= -1e-6 and b.top() >= -1e-6 and b.right() <= bed[0] + 1e-6
                                      and b.bottom() <= bed[1] + 1e-6):
            dx, dy = bed[0] / 2 - b.center().x(), bed[1] / 2 - b.center().y()
        if dx or dy:
            ops.transform_all(shapes, QTransform.fromTranslate(dx, dy))
        plan["shifted"] = bool(dx or dy)
        moved, shown = [], []

        def do():
            for idx, cs in plan["layers"].items():
                self.doc.layers[idx] = cs
            self.doc.images.update(plan["images"])
            for s in shapes:
                self.doc.add(s)
            moved[:] = self.doc.keep_photos_apart(shapes, TOOL_LAYER)
            shown[:] = self._show_layers_of(shapes)
            self.selection = list(shapes)
        self.run(label or tr("Importa progetto"), do)
        self.selection_changed.emit()
        self._tell_moved(moved)
        plan["shown"] = list(shown)
        return plan

    def _show_layers_of(self, shapes):
        """0.23.11: rende visibili i livelli nascosti delle forme appena aggiunte (dentro la stessa azione: Annulla
        toglie le forme e rimette il livello nascosto). -> i nomi dei livelli resi visibili."""
        idx = []
        for s in shapes:
            leaves = [leaf for leaf, _tf in s.leaves()] if hasattr(s, "leaves") else [s]
            for leaf in leaves or [s]:
                k = getattr(leaf, "layer", None)
                if k is not None and k not in idx:
                    idx.append(k)
        out = []
        for k in idx:
            cs = self.doc.layers.get(k)
            if cs is not None and not cs.show:
                cs.show = True
                out.append(f"C{int(k):02d}" + (f" «{cs.name}»" if getattr(cs, "name", "") else ""))
        return out

    def _tell_moved(self, moved):
        """Foto o disegni messi su un altro livello per non mescolarli: lo dico nella barra di stato."""
        if not moved:
            return
        leaf, _old, new = moved[-1]
        name = self.doc.layer(new).label()
        if isinstance(leaf, ImageShape):
            text = tr("Foto messa sul livello nuovo {0} (Immagine): foto e disegni vanno su livelli diversi. "
                      "Controlla le impostazioni del nuovo livello.", name)
        else:
            text = tr("Disegno messo sul livello nuovo {0}: il livello di partenza è per le foto (Immagine). "
                      "Controlla modalità, velocità e potenza del nuovo livello.", name)
        self.message.emit(text)

    def delete(self):
        sel = self.editable()
        if not sel:
            return
        self.run(tr("Elimina"), self.doc.remove, sel)
        self.select([])

    def transform(self, tf, label=tr("Trasforma"), shapes=None):
        shapes = shapes if shapes is not None else self.editable()
        if not shapes:
            return
        self.run(label, ops.transform_all, shapes, tf)

    def set_layer(self, index):
        sel = self.editable()
        if not sel:
            self.current_layer = index
            self.layer_assigned.emit(index)
            return

        moved = []

        def do():
            for s in sel:
                if isinstance(s, GroupShape):
                    for leaf, _ in s.leaves():
                        leaf.layer = index
                s.layer = index
                s.invalidate()
            self.doc.layer(index)
            moved[:] = self.doc.keep_photos_apart(sel, TOOL_LAYER)
            shown[:] = self._show_layers_of(sel)  # 0.23.12 (N10b): come per le forme nuove (0.23.11)
        shown = []
        self.run(tr("Cambia livello"), do)
        self.current_layer = index
        self._tell_moved(moved)
        if shown:
            self.message.emit(tr("Il livello {0} era nascosto: ora si vede, altrimenti quello che hai appena spostato "
                                 "lì sparirebbe dal piano.", ", ".join(shown)))
        # 0.20.5 (Stefano Modena, 16/11): nell'elenco Livelli la riga evidenziata restava quella di prima
        self.layer_assigned.emit(index)

    def recolor_layer(self, src, dst):
        """0.23.13 (Ale, 6/12: nel Banco, clic sul colore di uno strato): tutto lo strato `src` del piano aperto passa
        al livello `dst`. Se `dst` è libero (nessuna forma, in nessun piano) lo strato si porta dietro le sue
        impostazioni (modalità, velocità, potenza, passate, nome…): per chi guarda ha solo cambiato colore. Se `dst` è
        già usato, o è il livello strumenti, le forme si uniscono a quello e valgono le sue impostazioni. Le forme
        bloccate restano dove sono. Un'azione sola per Annulla.
        -> (forme spostate, "colore" | "unito" | "", forme bloccate lasciate)"""
        from ..core.document import CutSettings

        if src == dst or src == TOOL_LAYER:
            return 0, "", 0
        mine = [s for s in self.doc.shapes if any(leaf.layer == src for leaf, _ in s.leaves())]
        todo = [s for s in mine if not s.locked]
        left = len(mine) - len(todo)
        if not todo:
            return 0, "", left
        free = dst != TOOL_LAYER and dst not in self.doc.used_layer_indices()
        moved, shown = [], []

        def do():
            if free:
                self.doc.layers[dst] = CutSettings.from_dict({**self.doc.layer(src).to_dict(), "index": dst})
            else:
                self.doc.layer(dst)
            for s in todo:
                for leaf, _ in s.leaves():
                    if leaf.layer == src:
                        leaf.layer = dst
                if s.layer == src:
                    s.layer = dst
                s.invalidate()
            moved[:] = self.doc.keep_photos_apart(todo, TOOL_LAYER)
            shown[:] = self._show_layers_of(todo)
        self.run(tr("Cambia colore dello strato"), do)
        self.current_layer = dst
        self._tell_moved(moved)
        if shown:
            self.message.emit(tr("Il livello {0} era nascosto: ora si vede, altrimenti quello che hai appena spostato "
                                 "lì sparirebbe dal piano.", ", ".join(shown)))
        self.layer_assigned.emit(dst)
        return len(todo), ("colore" if free else "unito"), left

    def replace(self, old, new, label):
        """Sostituisce forme mantenendo la posizione nell'ordine di disegno."""
        new = [n for n in (new if isinstance(new, list) else [new]) if n is not None]

        def do():
            ids = {s.id for s in old}
            idx = min((i for i, s in enumerate(self.doc.shapes) if s.id in ids), default=len(self.doc.shapes))
            self.doc.remove(old)
            for k, n in enumerate(new):
                self.doc.shapes.insert(min(idx + k, len(self.doc.shapes)), n)
                self.doc.layer(n.layer)
            self.selection = list(new)
        self.run(label, do)
        self.selection_changed.emit()
        return new

    def modify(self, shape, label, **params):
        """Cambia i parametri di una forma (es. testo, raggio) in modo annullabile."""
        def do():
            for k, v in params.items():
                setattr(shape, k, v)
            shape.invalidate()
        self.run(label, do)

    # ================================================================ appunti
    def copy(self):
        sel = self.selection
        if not sel:
            return
        data = {"shapes": [s.to_dict() for s in sel], "images": list({i for s in sel for l, _ in s.leaves()
                                                                       if isinstance(l, ImageShape) for i in l.image_ids()})}
        self.clipboard = (data, {iid: self.doc.images.get(iid) for iid in data["images"]})
        md = QMimeData()
        md.setData(MIME, json.dumps(data).encode())
        if not _APPUNTI_A_FINE:
            import atexit

            atexit.register(_svuota_appunti)
            _APPUNTI_A_FINE.append(True)
        try:
            QGuiApplication.clipboard().setMimeData(md)
        except Exception:  # noqa: BLE001
            from .. import diag as _diag

            _diag.ignored("appunti")
        self.message.emit(f"Copiate {len(sel)} forme")

    def cut(self):
        self.copy()
        self.delete()

    def paste(self, at=None, in_place=False):
        if not self.clipboard:
            return []
        data, imgs = self.clipboard
        for iid, im in imgs.items():
            if im is not None and iid not in self.doc.images:
                self.doc.images[iid] = im
        shapes = []
        for d in data["shapes"]:
            shapes.append(renew_ids(shape_from_dict(d, self.doc.images)))  # anche i gruppi dentro i gruppi
        if not in_place:
            b = ops.union_bounds(shapes)
            if at is not None:
                ops.transform_all(shapes, QTransform.fromTranslate(at.x() - b.center().x(), at.y() - b.center().y()))
            else:
                ops.transform_all(shapes, QTransform.fromTranslate(5, -5))
        return self.add(shapes, tr("Incolla"))

    def duplicate(self):
        sel = self.selection
        if not sel:
            return
        copies = [s.clone() for s in sel]
        self.add(copies, tr("Duplica"))

    # ================================================================ operazioni
    def _need(self, n, msg):
        if len(self.editable()) < n:
            self.message.emit(msg)
            return False
        return True

    def group(self):
        if not self._need(2, tr("Seleziona almeno due forme da raggruppare")):
            return
        sel = self.editable()
        g = ops.group(sel)
        self.replace(sel, g, "Raggruppa")

    def ungroup(self):
        """Separa. Sui gruppi scioglie il gruppo (un livello per volta); 0.21.0: su un tracciato fatto di più figure
        staccate (Salda, booleane, Ricalca, testo, SVG) dà una forma per figura, ogni buco con il suo contorno."""
        groups = [s for s in self.editable() if isinstance(s, GroupShape)]
        paths = [s for s in self.editable() if not isinstance(s, (GroupShape, ImageShape)) and not s.role]
        split = [(s, ops.separate(s)) for s in paths]
        split = [(s, parts) for s, parts in split if parts]
        if not groups and not split:
            if any(s.locked for s in self.selection):
                self.message.emit(tr("Separa: la forma è bloccata (tasto destro → Sblocca)"))
            elif any(len(ops.break_apart(s) or []) > 1 for s in paths):
                # 0.23.18 (rapporto 2B0F: un SVG con il contorno e 44 decori dentro, «Separa» diceva solo «niente da
                # separare»): i pezzi ci sono, ma stanno tutti dentro un contorno, e Separa tiene ogni buco con il suo
                # contorno. Il comando giusto è Scomponi: lo si dice
                self.message.emit(tr("Separa tiene insieme un contorno e quello che ha dentro: qui i pezzi stanno "
                                     "tutti dentro un solo contorno. Per dividerli uno per uno usa Scomponi (Alt+B)"))
            else:
                self.message.emit(tr("Niente da separare: seleziona un gruppo o un tracciato fatto di più figure "
                                     "staccate"))
            return
        kids = []
        self.begin(tr("Separa"))
        for g in groups:
            idx = self.doc.shapes.index(g)
            children = ops.ungroup(g)
            self.doc.shapes[idx:idx + 1] = children
            kids += children
        for s, parts in split:
            idx = self.doc.shapes.index(s)
            self.doc.shapes[idx:idx + 1] = parts
            kids += parts
        self.selection = kids
        self.commit()
        self.selection_changed.emit()

    # ================================================================ 0.20.3: foto ritagliata con una forma
    def clip_photo(self):
        """«Ritaglia la foto con la forma»: la foto si vede e si incide solo dentro le forme chiuse selezionate. Le forme
        restano come contorno sul livello strumenti (mai inciso: per tagliarle si cambia livello) e vanno in un gruppo
        con la foto, così si spostano insieme. Su un gruppo già ritagliato: ritaglia di nuovo con la sagoma com'è ora
        (dopo averla modificata). -> True se fatto."""
        from ..core import photo_clip

        sel = self.editable()
        img, itf, outl, err = ops.clip_selection(sel)
        if err:
            self.message.emit(err)
            return False
        pieces = photo_clip.pieces_from(outl, itf)
        if not pieces or photo_clip.coverage(pieces, img.w, img.h) <= 0.0:
            self.message.emit(tr("Ritaglia la foto con la forma: la forma non copre la foto; mettila sopra la foto e "
                                 "riprova"))
            return False
        again = len(sel) == 1 and ops.is_clip_group(sel[0])
        old_groups = [] if again else [s for s in sel if ops.is_clip_group(s)]

        def do():
            if again:
                img.clip = pieces
                img.invalidate()
                self.selection = [sel[0]]
                return
            group_sel = sel
            if old_groups:  # 0.23.5: foto già ritagliata + forma nuova: il ritaglio di prima si scioglie
                freed = self._open_clip_groups(old_groups)
                group_sel = ([k for k in freed if any(leaf is img for leaf, _ in k.leaves())]
                             + [s for s in sel if s not in old_groups])
            self.clip_into_group(group_sel, img, outl, pieces)
        self.run(tr("Ritaglia la foto con la forma"), do)
        self.selection_changed.emit()
        return True

    def _open_clip_groups(self, groups):
        """0.23.5: scioglie i gruppi «foto ritagliata» prima di un ritaglio con una forma nuova (dentro un'azione già
        aperta). La sagoma messa da Prepara foto sparisce (la sostituisce la forma nuova); una sagoma disegnata dalla
        persona torna sul suo livello, come con «Togli il ritaglio». -> le forme rimaste sul piano."""
        out = []
        for g in groups:
            idx = self.doc.shapes.index(g)
            keep = []
            for k in ops.ungroup(g):
                if not isinstance(k, GroupShape) and ops.is_form_outline(k):
                    continue
                for leaf, _ in k.leaves():
                    lay = ops.outline_layer(leaf)
                    if lay is not None:
                        leaf.layer, leaf.role = lay, ""
                        leaf.invalidate()
                        self.doc.layer(lay)
                if isinstance(k, GroupShape) and k.children:
                    k.layer = k.children[0].layer
                keep.append(k)
            self.doc.shapes[idx:idx + 1] = keep
            out += keep
        return out

    def clip_into_group(self, sel, img, outl, pieces):
        """La foto ritagliata con le sagome `outl` e il gruppo del ritaglio (dentro un'azione già aperta: clip_photo e,
        0.20.9, Prepara foto con una forma). -> il gruppo."""
        img.clip = pieces
        img.invalidate()
        for leaf, _ in outl:
            if not leaf.role:
                leaf.role = ops.CLIP_OUTLINE + str(leaf.layer)
            leaf.layer = TOOL_LAYER
            leaf.invalidate()
        ids = {s.id for s in sel}
        order = [s for s in self.doc.shapes if s.id in ids]
        first = [s for s in order if any(leaf is img for leaf, _ in s.leaves())]
        kids = first + [s for s in order if s not in first]
        idx = min(i for i, s in enumerate(self.doc.shapes) if s.id in ids)
        self.doc.remove(order)
        g = GroupShape(kids, layer=kids[0].layer)
        g.role = ops.CLIP_ROLE
        self.doc.shapes.insert(min(idx, len(self.doc.shapes)), g)
        self.doc.layer(TOOL_LAYER)
        self.selection = [g]
        return g

    def unclip_photo(self):
        """«Togli il ritaglio»: la foto torna intera; il gruppo del ritaglio si separa e la sagoma torna sul suo livello.
        -> True se fatto."""
        sel = self.editable()
        photos = ops.clipped_photos(sel)
        groups = [s for s in sel if ops.is_clip_group(s)]
        if not photos and not groups:
            self.message.emit(tr("Togli il ritaglio: seleziona una foto ritagliata con una forma"))
            return False

        def do():
            for p in photos:
                p.clip = None
                p.invalidate()
            out = [s for s in sel if s not in groups]
            for g in groups:
                idx = self.doc.shapes.index(g)
                kids = ops.ungroup(g)
                for k in kids:
                    for leaf, _ in k.leaves():
                        lay = ops.outline_layer(leaf)
                        if lay is not None:
                            leaf.layer, leaf.role = lay, ""
                            leaf.invalidate()
                            self.doc.layer(lay)
                    if isinstance(k, GroupShape) and k.children:
                        k.layer = k.children[0].layer
                self.doc.shapes[idx:idx + 1] = kids
                out += kids
            self.selection = out
        self.run(tr("Togli il ritaglio"), do)
        self.selection_changed.emit()
        return True

    def cut_outline(self, distance=0.0):
        """0.20.6 (Evoluzione2): «Contorno da tagliare» di una foto ritagliata con una forma: un tracciato sul
        contorno della parte che si vede, allargato di `distance` mm (negativo = più stretto), sul livello attivo (se è
        un livello di disegni) o su quello che la forma aveva prima del ritaglio. Va nel gruppo del ritaglio, così si
        sposta con la foto; la sagoma resta sul livello strumenti. -> [tracciati creati]."""
        sel = self.editable()
        jobs = []  # (gruppo del ritaglio o None, foto, trasformazione della foto sul piano)
        for s in sel:
            for leaf, tf in s.leaves():
                if isinstance(leaf, ImageShape) and leaf.clip:
                    jobs.append((s if ops.is_clip_group(s) else None, leaf, tf, s))
        if not jobs:
            self.message.emit(tr("Contorno da tagliare: seleziona una foto ritagliata con una forma"))
            return []
        made = []
        moved = []

        def pick_layer(grp):
            lay = self.current_layer
            if 0 <= lay < TOOL_LAYER and self.doc.layer(lay).mode != "image":
                return lay
            if grp is not None:
                for leaf, _ in grp.leaves():
                    old = ops.outline_layer(leaf)
                    if old is not None and 0 <= old < TOOL_LAYER and self.doc.layer(old).mode != "image":
                        return old
            return lay if 0 <= lay < TOOL_LAYER else 0  # keep_photos_apart lo sposta se finisce con una foto

        def do():
            made.clear()
            batch = []
            for grp, img, tf, top in jobs:
                world = ops.cut_outline_path(img, tf, distance)
                if world.isEmpty():
                    continue
                lay = pick_layer(grp)
                if grp is not None:
                    inv, ok = grp.tf.inverted()
                    path = PathShape(inv.map(world) if ok else world, layer=lay)
                    path.role = ops.CUT_OUTLINE
                    grp.children.append(path)
                    grp.invalidate()
                    batch.append(grp)
                else:
                    path = PathShape(world, layer=lay)
                    path.role = ops.CUT_OUTLINE
                    self.doc.add(path)
                    batch.append(path)
                made.append(path)
            moved[:] = self.doc.keep_photos_apart(batch, TOOL_LAYER)
            self._show_layers_of(made)  # 0.23.11: un contorno su un livello nascosto non si vedrebbe
            self.selection = [top for _, _, _, top in jobs]
        self.run(tr("Contorno da tagliare"), do)
        self.selection_changed.emit()
        if not made:
            self.message.emit(tr("Contorno da tagliare: con questo scostamento non resta nessun contorno"))
            return []
        self._tell_moved(moved)
        order = [cs.index for cs in self.doc.used_layers()]
        first_cut = min(order.index(p.layer) for p in made if p.layer in order) if order else 0
        last_img = max((order.index(img.layer) for _, img, _, _ in jobs if img.layer in order), default=-1)
        if first_cut < last_img:  # il pezzo si staccherebbe prima di essere inciso
            self.message.emit(tr("Contorno da tagliare: il suo livello viene prima di quello della foto e la taglierebbe "
                                 "prima di inciderla; spostalo dopo nell'elenco dei livelli"))
        elif not moved:
            self.message.emit(tr("Contorno da tagliare sul livello {0}: controlla che sia un taglio (modalità Linea, "
                                 "potenza e passate)", self.doc.layer(made[0].layer).label()))
        return list(made)

    def convert_to_path(self):
        sel = [s for s in self.editable() if not isinstance(s, (ImageShape, GroupShape, PathShape))]
        if not sel:
            self.message.emit(tr("Seleziona rettangoli, ellissi, poligoni o testi da convertire"))
            return
        self.begin(tr("Converti in tracciato"))
        out = []
        for s in sel:
            p = ops.to_path(s)
            idx = self.doc.shapes.index(s)
            self.doc.shapes[idx] = p
            out.append(p)
        self.selection = out
        self.commit()
        self.selection_changed.emit()

    def boolean(self, op):
        sel = [s for s in self.editable() if not isinstance(s, ImageShape)]
        if len(sel) != 2:
            self.message.emit(tr("Le operazioni booleane lavorano su due forme chiuse: seleziona prima quella da tenere"))
            return
        names = {"union": tr("Unione"), "difference": tr("Differenza"), "intersection": tr("Intersezione"), "xor": tr("Esclusione")}
        res = ops.boolean(sel[0], sel[1], op)
        if res is None:
            self.message.emit(tr("Il risultato è vuoto: le forme non si sovrappongono?"))
            return
        self.replace(sel, res, names[op])

    # ------------------------------------------------------------------ 0.21.0: ritaglio dei vettori
    def crop_with_shape(self):
        """«Ritaglia con la forma»: la forma chiusa più in alto fra quelle selezionate ritaglia le altre e sparisce."""
        every = self.editable()
        photos = [leaf for s in every for leaf, _ in s.leaves() if isinstance(leaf, ImageShape) and not leaf.hidden]
        drawings = [s for s in every if not isinstance(s, ImageShape) and not ops.is_clip_group(s)]
        if len(every) == 2 and len(photos) == 1 and len(drawings) == 1:
            # 0.23.5: una foto e una forma sola: è il ritaglio della foto («Ritaglia la foto con la forma»). Prima
            # qui non succedeva niente, perché questo comando le foto non le tocca
            return [self.selection[0]] if self.clip_photo() else None
        sel = [s for s in every if not isinstance(s, ImageShape)]
        if len(sel) < 2:
            self.message.emit(tr("Ritaglia con la forma: seleziona i disegni da ritagliare e, sopra, la forma chiusa "
                                 "che fa da ritaglio"))
            return None
        order = {s.id: i for i, s in enumerate(self.doc.shapes)}
        cutter = max(sel, key=lambda s: order.get(s.id, -1))
        clip = ops.closed_polys([cutter])
        if not clip:
            self.message.emit(tr("Ritaglia con la forma: la forma più in alto deve essere chiusa (Modifica → Chiudi "
                                 "tracciati)"))
            return None
        return self._crop([s for s in sel if s is not cutter], clip, tr("Ritaglia con la forma"), remove=[cutter])

    def crop_to_bed(self, bed_w, bed_h):
        """«Ritaglia al piano»: quello che esce dal piano si toglie (i selezionati, o tutto se non c'è selezione)."""
        targets = [s for s in (self.editable() or [s for s in self.doc.shapes if not s.locked])
                   if not isinstance(s, ImageShape)]
        clip = [geom.Poly([(0.0, 0.0), (float(bed_w), 0.0), (float(bed_w), float(bed_h)), (0.0, float(bed_h))], True)]
        return self._crop(targets, clip, tr("Ritaglia al piano"))

    def _crop(self, targets, clip, label, remove=()):
        line_layers = {s.layer for s in targets if self.doc.layer(s.layer).mode == "line"}
        res = ops.crop(targets, clip, line_layers)
        changed = [(o, n) for o, n, ch in res if ch]
        if not changed and not remove:
            self.message.emit(tr("Niente da ritagliare: è già tutto dentro"))
            return []
        new = [n for _o, n in changed if n is not None]
        kept = [n for o, n, ch in res if not ch]

        def do():
            for o, n in changed:
                i = self.doc.shapes.index(o)
                if n is None:
                    del self.doc.shapes[i]
                else:
                    self.doc.shapes[i] = n
            if remove:
                self.doc.remove(list(remove))
            self.selection = new + kept
        self.run(label, do)
        self.selection_changed.emit()
        gone = sum(1 for _o, n in changed if n is None)
        self.message.emit(tr("{0}: {1} ritagliati, {2} tolti perché tutti fuori", label, len(new), gone))
        return new

    def weld(self):
        sel = [s for s in self.editable() if not isinstance(s, ImageShape)]
        if len(sel) < 1:
            return
        res = ops.weld(sel)
        if res is None:
            self.message.emit(tr("Nessuna forma chiusa da saldare"))
            return
        self.replace(sel, res, "Salda")

    def break_apart(self):
        out_all = []
        self.begin(tr("Scomponi"))
        for s in list(self.editable()):
            if isinstance(s, ImageShape):
                continue
            if isinstance(s, GroupShape):
                # 0.21.0: dentro un gruppo ogni forma tiene il suo livello e le foto restano foto
                parts = []
                for leaf, tf in s.leaves():
                    if isinstance(leaf, ImageShape):
                        leaf.tf = tf
                        leaf.invalidate()
                        parts.append(leaf)
                        continue
                    one = PathShape(tf.map(leaf.local_path()), layer=leaf.layer)
                    parts += ops.break_apart(one) or [one]
                idx = self.doc.shapes.index(s)
                self.doc.shapes[idx:idx + 1] = parts
                out_all += parts
                continue
            parts = ops.break_apart(s)
            if parts:
                idx = self.doc.shapes.index(s)
                self.doc.shapes[idx:idx + 1] = parts
                out_all += parts
        if out_all:
            self.selection = out_all
        self.commit()
        if out_all:
            self.select(out_all)
        else:
            self.message.emit(tr("Niente da scomporre"))

    def close_paths(self, tol=0.5):
        sel = [s for s in self.editable() if not isinstance(s, ImageShape)]
        res, n = ops.close_paths(sel, tol)
        if not n:
            self.message.emit(tr("Nessun tracciato da chiudere entro {0:g} mm", tol))
            return
        self.begin(tr("Chiudi tracciati"))
        new_sel = []
        for s, r in zip(sel, res):
            if r is not None:
                self.doc.shapes[self.doc.shapes.index(s)] = r
                new_sel.append(r)
            else:
                new_sel.append(s)
        self.selection = new_sel
        self.commit()
        self.selection_changed.emit()
        self.message.emit(f"Chiusi {n} tracciati")

    def auto_join(self, tol=0.05):
        sel = [s for s in self.editable() if not isinstance(s, (ImageShape, GroupShape))]
        if not sel:
            return
        res, n = ops.auto_join(sel, tol)
        self.replace(sel, res, "Unisci estremi")
        self.message.emit(f"{n} giunzioni")

    def reverse(self):
        sel = [s for s in self.editable() if not isinstance(s, (ImageShape, GroupShape))]
        if not sel:
            return
        self.replace(sel, [ops.reverse(s) for s in sel], "Inverti direzione")

    def offset(self, dist, direction, corner, keep_original=True, outer_only=False):
        sel = [s for s in self.editable() if not isinstance(s, ImageShape)]
        if not sel:
            return
        res = ops.offset_shapes(sel, dist, direction, corner, outer_only)
        if not res:
            self.message.emit(tr("L'offset non ha prodotto forme"))
            return
        if keep_original:
            self.add(res, tr("Offset"))
        else:
            self.replace(sel, res, "Offset")

    def delete_duplicates(self):
        dup = ops.find_duplicates(self.doc.shapes)
        if not dup:
            self.message.emit(tr("Nessun duplicato"))
            return
        self.run(tr("Elimina duplicati"), self.doc.remove, dup)
        self.select([s for s in self.selection if s not in dup])
        self.message.emit(tr("Eliminati {0} duplicati", len(dup)))

    # ================================================================ semplifica tracciati (0.19.6)
    def apply_simplified(self, changes):
        """[(foglia, percorso locale)] dal piano di core/simplify -> nel documento. Senza cronologia: va dentro un
        passo (run, oppure begin/commit della finestra con l'anteprima). I gruppi ricalcolano il loro disegno."""
        for leaf, path in changes:
            leaf.set_path(path)

        def walk(s):
            if isinstance(s, GroupShape):
                for c in s.children:
                    walk(c)
                s.invalidate()
        for s in self.doc.shapes:
            walk(s)

    def simplify(self, tol, angle, lines_only=False):
        """Semplifica i tracciati selezionati in un passo (senza finestra). -> Stats, o None se non c'è un tracciato."""
        from ..core import simplify

        items, skipped = simplify.targets(self.editable())
        if not items:
            self.message.emit(tr("Seleziona dei tracciati da semplificare (rettangoli e testi: prima Converti in "
                                 "tracciato)"))
            return None
        changes, st = simplify.plan(items, tol, angle, lines_only)
        st.skipped = skipped
        if not changes:
            self.message.emit(tr("Niente da semplificare entro {0:g} mm", simplify.clamp_tol(tol)))
            return st
        self.run(tr("Semplifica tracciati"), self.apply_simplified, changes)
        self.message.emit(tr("Semplificati {0} tracciati: nodi da {1} a {2}", st.shapes, st.nodes_before,
                             st.nodes_after))
        return st

    def trim_shape(self, shape, subs, tenuto=None):
        """Forbici (0.17.16): la forma diventa il tracciato rimasto (stesso id e livello), o sparisce se non resta niente.
        0.17.17: il resto si aggancia alle forme dello stesso livello che tocca con gli estremi (core/trim.connect): una
        forma sola, con gli anelli chiusi, che si sposta e si riempie come un pezzo unico. Un passo nella cronologia.
        tenuto (0.25.1, rapporto 058A): il tratto tolto (Subpath) non si butta, diventa una linea sul livello attivo."""
        from ..core import nodes as _nodes, trim as _trim
        from ..core.document import PathShape

        if shape not in self.doc.shapes:
            return
        self.begin(tr("Taglia eccedenza") if tenuto is None else tr("Tratto su un altro livello"))
        idx = self.doc.shapes.index(shape)
        if subs:
            new = PathShape(_nodes.to_path(subs), layer=shape.layer)
            new.id = shape.id
            self.doc.shapes[idx] = new
            taken, joined = _trim.connect(self.doc, new)
            merged = PathShape(_nodes.to_path(joined), layer=new.layer)
            merged.id = new.id
            gone = [new] + taken
            at = min(self.doc.shapes.index(g) for g in gone)  # resta al posto della più in basso
            for g in gone:
                self.doc.shapes.remove(g)
            self.doc.shapes.insert(at, merged)
            ids = {g.id for g in gone} | {shape.id}
            sel = [merged if (s is shape or s.id in ids) else s for s in self.selection]
            self.selection = list(dict.fromkeys(sel))
        else:
            del self.doc.shapes[idx]
            self.selection = [s for s in self.selection if s is not shape]
        mostrati = []
        if tenuto is not None:
            linea = PathShape(_nodes.to_path([tenuto]), layer=self.current_layer)
            self.doc.shapes.append(linea)
            mostrati = self._show_layers_of([linea])
        self.commit()
        self.selection_changed.emit()
        if mostrati:
            self.message.emit(tr("Il livello {0} era nascosto: ora si vede, altrimenti quello che hai appena spostato lì "
                                 "sparirebbe dal piano.", ", ".join(mostrati)))

    def align(self, kind):
        """0.23.6 (Schivo): la forma scelta per prima resta ferma e le altre si allineano a lei. Una forma bloccata
        fa da riferimento comunque (non si può spostare): prima, con una bloccata e una libera, non succedeva niente.
        Selezione senza un ordine (riquadro, Seleziona tutto): come sempre, tutte sull'ingombro della selezione."""
        sel = self.editable()
        locked = [s for s in self.selection if s.locked]
        first = self.first_selected()
        ref = (first if first in locked else locked[0]) if locked else first
        movers = [s for s in sel if s is not ref]
        if not movers or (ref is None and len(sel) < 2):
            self.message.emit(tr("Seleziona almeno due forme da allineare"))
            return
        self.run(tr("Allinea"), ops.align, movers, kind, ref.bounds() if ref is not None else None)
        if ref is not None:
            self.message.emit(tr("Allineate alla forma bloccata, che resta ferma") if ref.locked else
                              tr("Allineate alla prima forma selezionata, che resta ferma"))

    def distribute(self, axis, mode):
        if not self._need(3, tr("Seleziona almeno tre forme da distribuire")):
            return
        self.run(tr("Distribuisci"), ops.distribute, self.editable(), axis, mode)

    def same_size(self, which):
        """0.23.6 (Ale): la misura la dà la prima forma selezionata, come in Allinea (prima era l'ultima). Una forma
        bloccata dà la misura comunque. Selezione senza un ordine (riquadro, Seleziona tutto): l'ultima, come prima."""
        sel = self.editable()
        locked = [s for s in self.selection if s.locked]
        first = self.first_selected()
        ref = (first if first in locked else locked[0]) if locked else (first or (sel[-1] if sel else None))
        targets = [s for s in sel if s is not ref]
        if ref is None or not targets:
            self.message.emit(tr("Seleziona almeno due forme: la prima dà la misura"))
            return
        self.run(tr("Stessa misura"), ops.same_size, targets, ref, which)

    def flip(self, horizontal):
        if self.editable():
            self.run(tr("Rifletti"), ops.flip, self.editable(), horizontal)

    def rotate(self, deg):
        if self.editable():
            self.run(tr("Ruota"), ops.rotate, self.editable(), deg)

    def move_to(self, anchor, rect):
        if self.editable():
            self.run(tr("Sposta sul piano"), ops.move_to_anchor, self.editable(), anchor, rect)

    def grid_array(self, cols, rows, dx, dy, spacing="gap", shift=0.0, mirror=False, group=False):
        sel = self.editable()
        if not sel:
            return
        copies = ops.grid_array(sel, cols, rows, dx, dy, spacing, shift, mirror)
        if group:
            self.replace(sel, ops.group(sel + copies), "Serie a griglia")
        else:
            self.add(copies, tr("Serie a griglia"))
            self.select(sel + copies)

    def circular_array(self, count, center, start, end, rotate_copies=True, group=False):
        sel = self.editable()
        if not sel:
            return
        copies = ops.circular_array(sel, count, center, start, end, rotate_copies)
        if group:
            self.replace(sel, ops.group(sel + copies), "Serie circolare")
        else:
            self.add(copies, tr("Serie circolare"))
            self.select(sel + copies)

    def copy_along_path(self, count, rotate_copies=True):
        sel = self.editable()
        if len(sel) < 2:
            self.message.emit(tr("Seleziona prima le forme da copiare e per ultimo il tracciato guida"))
            return
        path = sel[-1]
        objs = sel[:-1]
        copies = ops.copy_along_path(objs, path, count, rotate_copies)
        self.add(copies, tr("Copia lungo tracciato"))

    # ================================================================ 0.21.1: grigio delle forme (France_o)
    def gray_targets(self, shapes=None):
        """Le forme a cui si può dare un grigio: forme vere (non foto, non sagome) su un livello in Riempimento, anche
        dentro i gruppi. -> lista di forme (vuota se nella selezione non ce n'è)."""
        out = []
        for s in (self.selection if shapes is None else shapes):
            for leaf, _ in s.leaves():
                if isinstance(leaf, ImageShape) or leaf.role or leaf.hidden:
                    continue
                cs = self.doc.layers.get(leaf.layer)
                if cs is not None and cs.mode == "fill":
                    out.append(leaf)
        return out

    def apply_gray(self, gray, shapes=None):
        """Dà il grigio `gray` (0 nero … 255 bianco, None = nessuno) alle forme e accende «Potenza dal grigio» sui loro
        livelli (come fa l'importazione degli SVG). Senza registrare: va fra begin() e commit(), oppure con set_gray.
        -> i livelli su cui «Potenza dal grigio» si è acceso ora."""
        from ..core.document import clean_gray

        g = clean_gray(gray)
        turned = []
        for leaf in self.gray_targets(shapes):
            leaf.gray = g
            leaf.invalidate()
            cs = self.doc.layers.get(leaf.layer)
            if g is not None and cs is not None and not getattr(cs, "gray_power", False):
                cs.gray_power = True
                turned.append(leaf.layer)
        return turned

    def set_gray(self, gray, shapes=None):
        """Come apply_gray, in un solo passo di Annulla. -> i livelli su cui «Potenza dal grigio» si è acceso."""
        if not self.gray_targets(shapes):
            return []
        return self.run(tr("Grigio della forma"), self.apply_gray, gray, shapes)

    def lock(self, locked=True):
        if not self.selection:
            return

        def do():
            for s in self.selection:
                s.locked = locked
        self.run(tr("Blocca") if locked else tr("Sblocca"), do)

    def order(self, where):
        sel = self.selection
        if not sel:
            return

        def do():
            rest = [s for s in self.doc.shapes if s not in sel]
            self.doc.shapes = rest + list(sel) if where == "front" else list(sel) + rest
        self.run(tr("Ordine"), do)
