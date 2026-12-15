# FreeLaserCut — extension for 0.23.7, GPL-3.0-or-later
"""Small Z-reference panel. Only its new strings are provided here.
Existing locale catalogs and i18n.py are deliberately untouched.
"""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget

from ..i18n import extend, language, tr
from ..theme import C, DARK, LIGHT

_STRINGS = [
    ('Memorizza Z = 0', 'Set Z = 0', 'Ustaw Z = 0'),
    ('Vai a Z = 0', 'Go to Z = 0', 'Przejdź do Z = 0'),
    ('Cancella lo zero Z', 'Clear Z zero', 'Wyczyść punkt zerowy Z'),
    ('Z = 0: non memorizzato', 'Z = 0: not saved', 'Z = 0: niezapisane'),
    ('Z = 0: memorizzato', 'Z = 0: saved', 'Z = 0: zapisane'),
    ('Z = 0: memorizzato, da verificare', 'Z = 0: saved, check homing', 'Z = 0: zapisane, sprawdź bazowanie'),
    ('Z = 0: memorizzato, attendi', 'Z = 0: saved, wait', 'Z = 0: zapisane, poczekaj'),
    ('Z = 0: ritorno in corso', 'Z = 0: returning', 'Z = 0: trwa powrót'),
    ('Salva la posizione macchina Z attuale per questa sessione, senza movimento.',
     'Save the current machine Z for this session, without moving.',
     'Zapamiętuje aktualną wysokość Z do końca sesji, bez ruchu głowicy.'),
    ('Torna alla quota memorizzata muovendo solo Z, con il laser spento.',
     'Return to the saved height, moving only Z, with the laser off.',
     'Wraca do zapisanej wysokości wyłącznie osią Z, przy wyłączonym laserze.'),
    ('Dimentica la quota salvata senza muovere la macchina.',
     'Forget the saved height without moving the machine.',
     'Usuwa zapamiętaną wysokość bez poruszania maszyną.'),
    ('Conferma che anche Z ha raggiunto il suo finecorsa durante l’ultimo homing. Memorizzare questa quota?',
     'Confirm that Z also reached its homing switch during the last homing. Save this height?',
     'Potwierdź, że podczas ostatniego bazowania również oś Z dojechała do swojej krańcówki. Zapisać tę wysokość?'),
    ('Conferma che Z è stata realmente referenziata nell’ultimo homing e che il percorso verso la quota salvata '
     'è libero (materiale, morsetti, piano). La macchina muoverà solo Z. Continuare?',
     'Confirm that Z was actually homed in the last homing cycle and that the path to the saved height is clear '
     '(material, clamps, bed). Only Z will move. Continue?',
     'Potwierdź, że oś Z rzeczywiście została zbazowana w ostatnim cyklu oraz że droga do zapisanej wysokości '
     'jest wolna (materiał, uchwyty, stół). Poruszy się tylko Z. Kontynuować?'),
    ('La posizione o lo stato è cambiato. Nessun movimento avviato; riprova a macchina ferma.',
     'The position or state changed. No movement started; try again when idle.',
     'Pozycja lub stan maszyny się zmieniły. Nie rozpoczęto ruchu. Ponów próbę po zatrzymaniu maszyny.'),
    ('Prima collega la macchina, leggi le impostazioni e fai l’homing anche di Z. Le quote devono essere in mm.',
     'Connect the machine, read its settings and home Z as well. Status positions must be in mm.',
     'Połącz maszynę, odczytaj jej ustawienia i wykonaj bazowanie również osi Z. Sterownik musi raportować pozycje w mm.'),
    ('Z = 0: memorizzato, ritorno non completato', 'Z = 0: saved, return not completed',
     'Z = 0: zapisane, powrót nieukończony'),
    ('Controlla lo stato e i messaggi della macchina prima di riprovare.',
     'Check the machine state and messages before retrying.',
     'Sprawdź stan i komunikaty maszyny przed ponowną próbą.'),
    ('Quota Z rispetto allo zero memorizzato. Il valore segue la posizione comunicata dalla macchina.',
     'Z height relative to the saved zero. The value follows the position reported by the machine.',
     'Bieżąca wysokość Z względem zapamiętanego zera, według pozycji raportowanej przez maszynę.'),
    ('Quota relativa non disponibile: manca lo zero salvato o una posizione macchina valida.',
     'Relative height unavailable: no saved zero or valid machine position.',
     'Brak odczytu: nie zapisano zera lub pozycja maszyny nie jest wiarygodna.'),
]
extend({lang: {row[0]: row[i] for row in _STRINGS} for lang, i in [('en', 1), ('pl', 2)]})


class ZReferenceBox(QWidget):
    def __init__(self, ctl, get_profile, parent=None):
        super().__init__(parent)
        self.ctl, self.get_profile = ctl, get_profile
        self.context = None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(3)
        self.indicator = QLabel()
        self.indicator.setWordWrap(True)
        status_row = QHBoxLayout()
        status_row.setContentsMargins(0, 0, 0, 0)
        status_row.setSpacing(6)
        status_row.addWidget(self.indicator, 1)
        self.relative_label = QLabel("Z: —")
        self.relative_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        status_row.addWidget(self.relative_label, 0)
        v.addLayout(status_row)
        self.b_set = QPushButton(tr('Memorizza Z = 0'))
        self.b_go = QPushButton(tr('Vai a Z = 0'))
        self.b_clear = QPushButton(tr('Cancella lo zero Z'))
        self.b_set.setToolTip(tr(_STRINGS[8][0]))
        self.b_go.setToolTip(tr(_STRINGS[9][0]))
        self.b_clear.setToolTip(tr(_STRINGS[10][0]))
        for b in (self.b_set, self.b_go, self.b_clear):
            v.addWidget(b)
        self.b_set.clicked.connect(self.save)
        self.b_go.clicked.connect(self.go)
        self.b_clear.clicked.connect(self.clear)
        self.timer = QTimer(self)
        self.timer.setInterval(300)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.refresh()

    def refresh(self):
        p = self.get_profile()
        z = bool(getattr(p, 'z_motor', False))
        context = (getattr(p, 'name', None), getattr(p, 'model', None), z, bool(self.ctl.rotary_z))
        if self.context is not None and context != self.context:
            self.ctl.clear_z_reference(invalidate=True)
        self.context = context
        self.setVisible(z)
        st = self.ctl.z_reference_state()
        self.b_set.setEnabled(z and st['can_save'])
        self.b_go.setEnabled(z and st['can_return'])
        self.b_clear.setEnabled(z and st['saved'] is not None and not st['moving'])
        if st['moving']:
            text, color = _STRINGS[7][0], 'warn'
        elif st['saved'] is None:
            text, color = _STRINGS[3][0], 'muted'
        elif st['failed']:
            text, color = _STRINGS[15][0], 'warn'
        elif st['can_return']:
            text, color = _STRINGS[4][0], 'success'
        elif not st['homed'] or st['can_save']:
            text, color = _STRINGS[5][0], 'warn'
        else:
            text, color = _STRINGS[6][0], 'warn'
        self.indicator.setText(tr(text))
        self.indicator.setStyleSheet(f"color:{C[color]}; font-weight:600;")
        self.indicator.setToolTip(tr(_STRINGS[14][0]) if not st['homed'] else
                                  tr(_STRINGS[16][0]) if st['failed'] else '')
        self.refresh_relative(st.get('relative_z') if z else None)

    def refresh_relative(self, value):
        # Use the same green as the saved-zero indicator. Keep blue independent
        # of the user's accent selection; yellow is not an alarm here.
        palette = LIGHT if C['light'] else DARK
        if value is None:
            text, color = 'Z: —', C['muted']
            tip = _STRINGS[18][0]
        else:
            # Colour follows the displayed hundredth; never show negative zero.
            value = round(value, 2)
            if value == 0:
                number, color = '0.00', C['success']
            elif value < 0:
                number = f'{value:.2f}'
                color = '#896400' if C['light'] else '#F6D365'
            else:
                number, color = f'+{value:.2f}', palette['accent_hi']
            if language() in ('pl', 'it', 'de', 'fr', 'es', 'pt'):
                number = number.replace('.', ',')
            text, tip = f'Z: {number} mm', _STRINGS[17][0]
        self.relative_label.setText(text)
        self.relative_label.setStyleSheet(f'color:{color}; font-weight:700;')
        self.relative_label.setToolTip(tr(tip))

    def confirm(self, text):
        return QMessageBox.question(self, 'Z = 0', tr(text), QMessageBox.Yes | QMessageBox.No,
                                    QMessageBox.No) == QMessageBox.Yes

    def save(self):
        self.refresh()
        st = self.ctl.z_reference_state()
        if self.b_set.isEnabled() and st['can_save'] and self.confirm(_STRINGS[11][0]):
            self.refresh()
            if not self.ctl.save_z_reference(st['generation'], st['z']):
                QMessageBox.information(self, 'Z = 0', tr(_STRINGS[13][0]))
        self.refresh()

    def go(self):
        self.refresh()
        st = self.ctl.z_reference_state()
        if self.b_go.isEnabled() and st['can_return'] and self.confirm(_STRINGS[12][0]):
            self.refresh()
            if not self.ctl.return_z_reference(st['generation'], st['z'], st['saved']):
                QMessageBox.information(self, 'Z = 0', tr(_STRINGS[13][0]))
        self.refresh()

    def clear(self):
        self.ctl.clear_z_reference()
        self.refresh()
