# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.10 (Valerio, 30/11/2026): Incolla (Ctrl+V) prende anche quello che è stato copiato fuori da FreeLaserCut.

- un'immagine copiata nel browser (tasto destro → «Copia immagine») o da un programma di grafica → si importa come
  foto, nel punto del piano dove sta il mouse, esattamente come trascinare sul piano lo stesso file (stesse misure:
  10 punti per millimetro se l'immagine non dice la sua risoluzione; parte trasparente mai incisa);
- un disegno SVG copiato da un programma di disegno vettoriale → si importa come disegno;
- file copiati nella cartella (Esplora risorse, Finder) → si importano come se si trascinassero sul piano (solo
  disegni e immagini: progetti e G-code no, perché aprirebbero un'altra cosa).
Le forme copiate dentro FreeLaserCut hanno sempre la precedenza: se l'ultima cosa copiata è una forma di FreeLaserCut
si incolla quella, come prima. Niente passa da Internet: si usa solo quello che è già negli appunti del computer.
"""
import io
import os
import shutil
import tempfile

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF
from PySide6.QtGui import QGuiApplication, QImage

from ..core import io_formats
from ..i18n import tr
from .editor import MIME

SVG_MIME = ("image/svg+xml", "image/svg+xml-compressed")
MAX_LATO = 20000  # pixel: un'immagine più grande è quasi certamente un errore (e riempirebbe la memoria)


def _appunti():
    try:
        return QGuiApplication.clipboard().mimeData()
    except Exception:  # noqa: BLE001
        return None


def cosa_ce(md=None):
    """Che cosa incollerebbe Incolla: 'forme' (di FreeLaserCut), 'svg', 'file', 'immagine' o None (niente di esterno:
    si incollano le forme copiate prima, se ci sono)."""
    md = md if md is not None else _appunti()
    if md is None:
        return None
    if md.hasFormat(MIME):
        return "forme"
    if any(md.hasFormat(m) for m in SVG_MIME):
        return "svg"
    if _file_locali(md):
        return "file"
    if md.hasImage():
        return "immagine"
    return None


def _file_locali(md):
    if not md.hasUrls():
        return []
    ok = io_formats.VECTOR_EXT + io_formats.IMAGE_EXT
    out = []
    for u in md.urls():
        if u.isLocalFile():
            p = u.toLocalFile()
            if os.path.isfile(p) and os.path.splitext(p)[1].lower() in ok:
                out.append(p)
    return out


def _immagine_png(md, dest):
    """L'immagine degli appunti salvata come PNG senza risoluzione dichiarata (così prende le misure di un file
    scaricato dal web). False se non c'è un'immagine valida."""
    img = md.imageData()
    if not isinstance(img, QImage):
        img = QImage(img) if img is not None else QImage()
    if img.isNull() or img.width() < 1 or img.height() < 1 or max(img.width(), img.height()) > MAX_LATO:
        return False
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    if not img.save(buf, "PNG"):
        return False
    buf.close()
    from PIL import Image

    pil = Image.open(io.BytesIO(bytes(ba)))
    pil.load()
    pil.info.pop("dpi", None)
    pil.save(dest, "PNG")
    return True


def incolla(win, in_place=False):
    """Il comando Incolla della finestra. True se ha incollato qualcosa venuto da fuori."""
    md = _appunti()
    tipo = cosa_ce(md)
    at = None if in_place else QPointF(win.canvas.cursor_bed)
    if tipo in (None, "forme"):
        win.editor.paste(at=at, in_place=in_place)
        return False
    if tipo == "file":
        win.import_files(_file_locali(md), at=at)
        return True
    cartella = tempfile.mkdtemp(prefix="flc-incolla-")
    try:
        if tipo == "svg":
            fmt = next(m for m in SVG_MIME if md.hasFormat(m))
            dati = bytes(md.data(fmt))
            if fmt.endswith("compressed"):
                import gzip

                dati = gzip.decompress(dati)
            p = os.path.join(cartella, tr("Disegno incollato") + ".svg")
            with open(p, "wb") as f:
                f.write(dati)
        else:
            p = os.path.join(cartella, tr("Immagine incollata") + ".png")
            if not _immagine_png(md, p):
                win.statusBar().showMessage(tr("Negli appunti non c'è un'immagine che si possa incollare"), 5000)
                return False
        win.import_files([p], at=at)
        return True
    finally:
        shutil.rmtree(cartella, ignore_errors=True)
