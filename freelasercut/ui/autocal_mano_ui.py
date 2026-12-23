# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Calibrazione «a mano» della telecamera del piano (0.23.19): la foto dal vivo, semitrasparente, sopra il disegno del
piano; quattro maniglie per deformarla, trascinamento per spostarla, rotella per ingrandirla. I conti stanno in
core/autocal_mano.py. Il file della calibrazione cambia solo con «Usa questa»."""
import cv2
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QSlider, QVBoxLayout, QWidget)

from freelasercut.i18n import tr

from .. import camera_calib as CC
from ..core import autocal_lavori as AL
from ..core import autocal_mano as AM
from ..theme import C
from . import autocal_ui as AU

BORDO = 0.14  # spazio attorno al piano, per vedere dove finisce la foto
PRESA = 16.0  # px dello schermo: quanto vicino a una maniglia si deve premere


class PianoMano(QWidget):
    """Il piano (bordo, griglia, disegno, testa) con la foto sopra. Coordinate del piano in mm, Y verso l'alto."""

    def __init__(self, mano, disegno=None, larga=860, alta=600, al_cambio=None):
        super().__init__()
        self.mano = mano
        self.disegno = disegno  # QPainterPath in mm del piano
        self.testa = None  # (x, y) mm, se la macchina è collegata e sa dov'è
        self.opaca = 0.6
        self._al_cambio = al_cambio
        self._foto = None  # foto senza la distorsione della lente
        self._mappe = None
        self._cache = None
        self._presa = None  # 0…3 maniglia, "tutto", None
        self._da = None
        bx, by = mano.bed
        self.s = min(larga / (bx * (1 + 2 * BORDO)), alta / (by * (1 + 2 * BORDO)))
        self.setFixedSize(int(bx * (1 + 2 * BORDO) * self.s), int(by * (1 + 2 * BORDO) * self.s))
        self.setMouseTracking(True)
        self.setCursor(Qt.OpenHandCursor)

    # ---------------------------------------------------------------- coordinate
    def a_schermo(self, x, y):
        bx, by = self.mano.bed
        return QPointF((x + bx * BORDO) * self.s, (by * (1 + BORDO) - y) * self.s)

    def a_piano(self, p):
        bx, by = self.mano.bed
        return p.x() / self.s - bx * BORDO, by * (1 + BORDO) - p.y() / self.s

    # ---------------------------------------------------------------- foto
    def metti_foto(self, foto):
        if any(self.mano.k):
            if self._mappe is None:
                h, w = foto.shape[:2]
                jj, ii = np.meshgrid(np.arange(w, dtype=float), np.arange(h, dtype=float))
                m = self.mano.modello()
                uv = CC._distort(np.stack([jj.ravel(), ii.ravel()], axis=1), m.c, m.f, self.mano.k)
                self._mappe = (uv[:, 0].reshape(h, w).astype(np.float32), uv[:, 1].reshape(h, w).astype(np.float32))
            foto = cv2.remap(foto, *self._mappe, cv2.INTER_LINEAR)
        self._foto = foto
        self.cambiata()

    def cambiata(self):
        self._cache = None
        self.update()

    def _immagine(self):
        """La foto vista sul piano, con lo sfondo trasparente dove non c'è."""
        if self._foto is None:
            return None
        if self._cache is None:
            bx, by = self.mano.bed
            # schermo → piano → foto
            V = np.array([[1 / self.s, 0, -bx * BORDO], [0, -1 / self.s, by * (1 + BORDO)], [0, 0, 1.0]])
            M = self.mano.H() @ V
            w, h = self.width(), self.height()
            f = cv2.warpPerspective(self._foto, M, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
            a = cv2.warpPerspective(np.full(self._foto.shape[:2], 255, np.uint8), M, (w, h),
                                    flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP)
            bgra = np.ascontiguousarray(np.dstack([f, a]))
            self._cache = QImage(bgra.data, w, h, bgra.strides[0], QImage.Format_ARGB32).copy()
        return self._cache

    # ---------------------------------------------------------------- disegno
    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#0B1120"))
        bx, by = self.mano.bed
        piano = QRectF(self.a_schermo(0, by), self.a_schermo(bx, 0))
        p.fillRect(piano, QColor("#1A2336"))
        img = self._immagine()
        if img is not None:
            p.setOpacity(self.opaca)
            p.drawImage(0, 0, img)
            p.setOpacity(1.0)
        p.setPen(QPen(QColor(255, 255, 255, 55), 1))
        for x in range(0, int(bx) + 1, 50):
            p.drawLine(self.a_schermo(x, 0), self.a_schermo(x, by))
        for y in range(0, int(by) + 1, 50):
            p.drawLine(self.a_schermo(0, y), self.a_schermo(bx, y))
        p.setPen(QPen(QColor(C["accent_hi"]), 2))
        p.drawRect(piano)
        if self.disegno is not None:
            p.save()
            o = self.a_schermo(0, 0)
            p.translate(o)
            p.scale(self.s, -self.s)
            pen = QPen(QColor(255, 170, 60), 1.5)
            pen.setCosmetic(True)
            p.setPen(pen)
            p.drawPath(self.disegno)
            p.restore()
        if self.testa is not None:
            c = self.a_schermo(*self.testa)
            for col, w in ((QColor(0, 0, 0, 180), 5), (QColor(90, 230, 120), 2)):
                p.setPen(QPen(col, w))
                p.drawLine(c - QPointF(16, 0), c + QPointF(16, 0))
                p.drawLine(c - QPointF(0, 16), c + QPointF(0, 16))
                p.drawEllipse(c, 8, 8)
        p.setFont(QFont(p.font().family(), 9, QFont.Bold))
        for i, (x, y) in enumerate(self.mano.c):
            c = self.a_schermo(x, y)
            p.setPen(QPen(QColor(0, 0, 0, 200), 3))
            p.setBrush(QColor(255, 220, 60) if self._presa == i else QColor(C["accent_hi"]))
            p.drawEllipse(c, 10, 10)
            p.setPen(QColor(10, 15, 25))
            p.drawText(QRectF(c.x() - 10, c.y() - 10, 20, 20), Qt.AlignCenter, str(i + 1))
        p.end()

    # ---------------------------------------------------------------- mouse
    def _sotto(self, pos):
        d = [((self.a_schermo(x, y) - pos).x() ** 2 + (self.a_schermo(x, y) - pos).y() ** 2) ** 0.5
             for x, y in self.mano.c]
        i = int(np.argmin(d))
        return i if d[i] <= PRESA else None

    def _fatto(self, perche):
        self.cambiata()
        if self._al_cambio is not None:
            self._al_cambio(perche)

    def mousePressEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            return
        i = self._sotto(ev.position())
        self._presa = "tutto" if i is None else i
        self._da = self.a_piano(ev.position())
        self.setCursor(Qt.ClosedHandCursor)
        self.update()

    def mouseMoveEvent(self, ev):
        if self._presa is None:
            self.setCursor(Qt.OpenHandCursor if self._sotto(ev.position()) is None else Qt.PointingHandCursor)
            return
        x, y = self.a_piano(ev.position())
        if self._presa == "tutto":
            perche = self.mano.sposta(x - self._da[0], y - self._da[1])
            if not perche:
                self._da = (x, y)
        else:
            bx, by = self.mano.bed  # la maniglia resta dove si può ancora prendere
            x = min(max(x, -bx * BORDO * 0.9), bx * (1 + BORDO * 0.9))
            y = min(max(y, -by * BORDO * 0.9), by * (1 + BORDO * 0.9))
            perche = self.mano.maniglia(self._presa, x, y)
        self._fatto(perche)

    def mouseReleaseEvent(self, _ev):
        if self._presa == "tutto":
            self.mano.riavvicina()  # le maniglie tornano ai loro posti: restano sempre a portata
            self._fatto("")
        self._presa = None
        self.setCursor(Qt.OpenHandCursor)
        self.update()

    def wheelEvent(self, ev):
        x, y = self.a_piano(ev.position())
        perche = self.mano.scala(1.02 ** (ev.angleDelta().y() / 120.0), x, y)
        if not perche:
            self.mano.riavvicina()
        self._fatto(perche)
        ev.accept()


class ManoDialog(QDialog):
    def __init__(self, win, parent=None):
        super().__init__(parent or win)
        self.win = win
        cam = win.camera
        self.src = cam.src
        self.setWindowTitle(tr("Calibra a mano"))
        foto = self.src.get(after=0, timeout=3.0)
        self.ok_foto = foto is not None
        if foto is None:
            foto = np.zeros((1080, 1920, 3), np.uint8)
        bed = (float(win.profile.bed_x), float(win.profile.bed_y))
        self._partenza = cam.model
        self.mano = AM.Mano(bed, (foto.shape[1], foto.shape[0]), cam.model)
        self._testa_usata = False
        lay = QVBoxLayout(self)
        t = QLabel(tr("Trascina i quattro punti finché la foto combacia con il bordo del piano, con un'incisione già fatta "
                      "o con la croce verde della testa. Trascina altrove per spostarla tutta; con la rotella la "
                      "ingrandisci. Basta arrivarci vicino: il primo lavoro la perfeziona."))
        t.setWordWrap(True)
        lay.addWidget(t)
        self.piano = PianoMano(self.mano, disegno_del_piano(win), al_cambio=self._cambio)
        self.piano.metti_foto(foto)
        lay.addWidget(self.piano, 0, Qt.AlignCenter)
        self.nota = QLabel(" ")
        self.nota.setStyleSheet("color: #E0A030;")
        lay.addWidget(self.nota)
        riga = QHBoxLayout()
        riga.addWidget(QLabel(tr("Trasparenza della foto")))
        self.sl = QSlider(Qt.Horizontal)
        self.sl.setRange(15, 100)
        self.sl.setValue(60)
        self.sl.setInvertedAppearance(True)
        self.sl.setMaximumWidth(180)
        self.sl.valueChanged.connect(self._opaca)
        riga.addWidget(self.sl)
        riga.addStretch(1)
        self.b_ruota = QPushButton(tr("Ruota di 90°"))
        self.b_ruota.clicked.connect(lambda: self._gesto(self.mano.ruota(90)))
        self.b_specchia = QPushButton(tr("Specchia"))
        self.b_specchia.clicked.connect(lambda: self._gesto(self.mano.specchia()))
        self.b_testa = QPushButton(tr("Sposta la testa"))
        self.b_testa.setToolTip(tr("Porta la testa in un angolo diverso a ogni clic, a laser spento: la croce verde dice "
                                   "dove si trova, e la foto lì deve mostrare la testa"))
        self.b_testa.clicked.connect(self._sposta_testa)
        self.b_capo = QPushButton(tr("Ricomincia"))
        self.b_capo.clicked.connect(self._ricomincia)
        for b in (self.b_testa, self.b_ruota, self.b_specchia, self.b_capo):
            b.setAutoDefault(False)
            riga.addWidget(b)
        lay.addLayout(riga)
        bot = QHBoxLayout()
        bot.addStretch(1)
        self.b_no = QPushButton(tr("Annulla"))
        self.b_no.setAutoDefault(False)
        self.b_no.clicked.connect(self.reject)
        self.b_usa = QPushButton(tr("Usa questa"))
        self.b_usa.setObjectName("primary")
        self.b_usa.setAutoDefault(False)
        self.b_usa.clicked.connect(self._usa)
        self.b_usa.setEnabled(self.ok_foto)
        bot.addWidget(self.b_no)
        bot.addWidget(self.b_usa)
        lay.addLayout(bot)
        self._angolo = 0
        if not self.ok_foto:
            self.nota.setText(tr("La telecamera non manda immagini."))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._vivo)
        self.timer.start(700)
        self._vivo()

    # ---------------------------------------------------------------- dal vivo
    def _vivo(self):
        ctl = self.win.ctl
        testa = None
        if ctl.connected and AU.zero_sicuro(self.win):
            testa = AU._testa(self.win)
        self.piano.testa = testa
        self.b_testa.setEnabled(testa is not None and self._testa_libera())
        if self.piano._presa is None and self.src is not None:  # mentre si trascina la foto resta ferma
            f = self.src.get(after=0, timeout=0.0)
            if f is not None and (f.shape[1], f.shape[0]) == self.mano.frame_size:
                self.ok_foto = True
                self.b_usa.setEnabled(True)
                self.piano.metti_foto(f)
        self.piano.update()

    def _testa_libera(self):
        """La testa si può spostare: macchina collegata, a riposo e azzerata, niente lavori, calibrazioni o rotativo."""
        win, ctl = self.win, self.win.ctl
        return bool(ctl.connected and not ctl.job_active and not ctl.checking and ctl.last_status.get("state") == "Idle"
                    and AU.zero_sicuro(win) and not win.calibrazione_in_corso() and not win.rotary_settings()
                    and not getattr(win.profile, "galvo", False))

    def _opaca(self, v):
        self.piano.opaca = v / 100.0
        self.piano.update()

    def _cambio(self, perche):
        self.nota.setText(tr(perche) if perche else " ")

    def _gesto(self, perche):
        if not perche:
            self.mano.riavvicina()
        self.piano.cambiata()
        self._cambio(perche)

    def _ricomincia(self):
        self.mano = AM.Mano(self.mano.bed, self.mano.frame_size, self._partenza)
        self.piano.mano = self.mano
        self._gesto("")

    def _sposta_testa(self):
        """A laser spento, dentro la zona sicura e lontano dai bordi, come i giri automatici."""
        from .. import head_camera as hc
        from ..core import autocal_clic as AK
        from ..core import autocal_testa as AT

        ctl = self.win.ctl
        if not self._testa_libera():
            return
        x0, y0, x1, y1 = hc.safe_box(self.win.profile, ctl)
        m = min(AT.MARGINE_BORDI, (x1 - x0) / 4.0, (y1 - y0) / 4.0)
        punti = AK.punti_da_visitare((x0 + m, y0 + m, x1 - m, y1 - m))
        ctl.send_line("M5 S0")
        self.win.goto_bed(*punti[self._angolo % len(punti)])
        self._angolo += 1
        self._testa_usata = True

    # ---------------------------------------------------------------- fine
    def _usa(self):
        from ..camera import camera_file

        cam = self.win.camera
        extra = {"camera_index": cam.combo.currentData()}
        extra.update(self.mano.extra(sulla_testa=self._testa_usata))
        try:
            AL.sostituisci(camera_file(), self.mano.modello(), extra)
        except (OSError, ValueError) as exc:
            self.nota.setText(tr("Non riesco a salvare: {0}", exc))
            return
        self.accept()

    def done(self, r):
        self.timer.stop()
        super().done(r)


def disegno_del_piano(win):
    """I contorni del disegno sul piano attivo, in mm (None se il piano è vuoto o troppo pesante da ridisegnare)."""
    path = QPainterPath()
    n = 0
    try:
        for sh in win.editor.doc.shapes:
            for leaf, tf in sh.leaves():
                pezzo = tf.map(leaf.local_path())
                n += pezzo.elementCount()
                if n > 60000:
                    return None
                path.addPath(pezzo)
    except Exception:  # noqa: BLE001 — il disegno qui è solo un aiuto
        return None
    return None if path.isEmpty() else path


def apri(win, parent=None):
    """-> True se la persona ha premuto «Usa questa»."""
    cam = win.camera
    if getattr(cam, "_searching", False):
        QMessageBox.information(parent or win, tr("Calibra a mano"), tr(
            "Sto ancora cercando le telecamere: aspetta qualche secondo e riprova."))
        return False
    if cam is None or cam.src is None or cam.is_phone():
        QMessageBox.information(parent or win, tr("Calibra a mano"), tr(
            "Scegli prima la telecamera che guarda il piano dall'alto, nel pannello Camera."))
        return False
    if win.ctl.job_active:
        QMessageBox.warning(parent or win, tr("Calibra a mano"), tr("C'è un lavoro in corso."))
        return False
    if win.calibrazione_in_corso():
        QMessageBox.warning(parent or win, tr("Calibra a mano"), tr(
            "C'è una calibrazione in corso: aspetta che finisca, o fermala."))
        return False
    if not cam._camera_del_piano_ok():
        return False
    dlg = ManoDialog(win, parent)
    fatto = dlg.exec() == QDialog.Accepted
    AU.butta(dlg)
    if fatto:
        AU.ricarica(win)
        AU.accendi(win)
    return fatto
