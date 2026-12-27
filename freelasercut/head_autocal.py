# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Autocalibrazione della camera della testa con l'ultimo lavoro (in prova): la procedura sulla macchina e i file.
I conti sono in core/autocal_camera_testa.py, la finestra in ui/autocal_testa_ui.py.

La procedura si avvia solo a mano e resta a laser spento: la testa va in al massimo 9 punti attorno al lavoro appena
inciso, sempre dentro la zona sicura delle calibrazioni (head_camera.safe_box), fa le foto, torna dov'era e misura.
Non cambia la calibrazione: rende un esito, e solo la persona può usarlo."""
import json
import os
import shutil

import cv2
import numpy as np

from . import camera_calib as cc
from . import head_camera as hc
from .camera import CalibrationCancelled
from .core import autocal_camera_testa as AT
from .i18n import tr

PRIMA = "head_camera_prima.json"  # la calibrazione di prima, accanto a quella in uso
MISURA = "camera-testa-lavoro.json"  # solo numeri: entra nel rapporto
CARTELLA = "autocal_testa_ultimo"  # foto e tratti dell'ultima misura: restano su questo computer


class HeadWorkJob(hc.HeadCalibration):
    """Foto del lavoro da più posizioni e misura (thread). finished(Esito | None, testo)."""

    incide = False

    def __init__(self, ctl, cam, profile, model, tratti):
        super().__init__(ctl, cam, profile, ask_confirm=False)
        self.model = model
        self.tratti = np.asarray(tratti, float).reshape(-1, 4)
        self.foto = []

    def _run(self):
        try:
            self._check()
            self._safe_off()
            punti = AT.posizioni(self.model, self.tratti, hc.safe_box(self.profile, self.ctl))
            if len(punti) < AT.FOTO_MIN:
                self._fine(None, tr(AT.MOTIVI["foto"]).capitalize() + ".")
                return
            L0 = self._head()
            n = len(punti)
            for i, (x, y) in enumerate(punti):
                self._check()
                self.progress.emit(i, n + 1, tr("Foto {0} di {1} del lavoro inciso, a laser spento…", i + 1, n))
                L = self._go_to(x, y)
                f = cc._avg(self._shot(3)).astype(np.uint8)
                self.foto.append(((float(L[0]), float(L[1])), f))
            self._go_to(*L0)
            self._check()
            self.progress.emit(n, n + 1, tr("Confronto le foto con il disegno…"))
            es = AT.misura(self.foto, self.tratti, self.model)
            self._check()
            self._note(f"autocalibrazione della camera della testa: {es.per_registro()}")
            self.progress.emit(n + 1, n + 1, tr("Fatto"))
            self._fine(es, testo_esito(es))
        except CalibrationCancelled:
            self._frena()
            self._safe_off()
            self._fine(None, tr("Misura annullata"))
        except Exception as exc:  # noqa: BLE001
            self._safe_off()
            self._fine(None, tr("Misura interrotta: {0}", exc))


def testo_esito(es):
    if es.bene:
        return tr("La camera della testa è già precisa: su questo lavoro lo scarto è di {0:.2f} mm. Niente da cambiare.",
                  es.prima_mm)
    if es.ok:
        return tr("Scarto su questo lavoro: adesso {0:.2f} mm, con la correzione {1:.2f} mm.", es.prima_mm, es.dopo_mm)
    return tr("Non corretta: {0}.", tr(es.motivo))


# ------------------------------------------------------------------ file
def _file(nome):
    return os.path.join(os.path.dirname(hc.head_file()), nome)


def usa(modello):
    """La calibrazione proposta prende il posto di quella in uso, che resta da parte."""
    if os.path.exists(hc.head_file()):
        shutil.copyfile(hc.head_file(), _file(PRIMA))
    modello.save()


def c_e_prima():
    return hc.HeadModel.load(_file(PRIMA)) is not None


def torna():
    """Scambia la calibrazione in uso con quella da parte. -> il modello rimesso, o None se non c'è."""
    prima = hc.HeadModel.load(_file(PRIMA))
    if prima is None:
        return None
    adesso = hc.HeadModel.load()
    prima.save()
    if adesso is not None:
        adesso.save(_file(PRIMA))
    return prima


def salva_misura(es, job):
    """Numeri per il rapporto e, solo su questo computer, foto e tratti dell'ultima misura. Mai un errore."""
    try:
        with open(_file(MISURA), "w", encoding="utf-8") as fh:
            json.dump({"teste": [L for L, _f in job.foto], **es.per_registro()}, fh, ensure_ascii=False, indent=1)
        cart = _file(CARTELLA)
        shutil.rmtree(cart, ignore_errors=True)
        os.makedirs(cart)
        for i, (_L, f) in enumerate(job.foto):
            cv2.imwrite(os.path.join(cart, f"foto-{i + 1}.png"), f)
        np.save(os.path.join(cart, "tratti.npy"), job.tratti)
        job.model.save(os.path.join(cart, "calibrazione.json"))
        shutil.copyfile(_file(MISURA), os.path.join(cart, "misura.json"))
    except Exception:  # noqa: BLE001
        pass


def testo_misura():
    try:
        with open(_file(MISURA), encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return ""
