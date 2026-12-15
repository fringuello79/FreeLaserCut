# FreeLaserCut — extension for 0.23.7, GPL-3.0-or-later
"""Integration test with the existing simulator; no physical laser is used.
Run from the source directory: python tests/test_z_reference_sim.py
"""
import os
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QCoreApplication
from freelasercut.grbl import GrblController, SIM_PORT

app = QCoreApplication.instance() or QCoreApplication([])
c = GrblController()
sent, messages = [], []
c.line_sent.connect(sent.append)
c.message.connect(messages.append)


def wait(pred, desc, timeout=8):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        app.processEvents()
        if pred():
            print('OK:', desc, flush=True)
            return
        time.sleep(0.02)
    raise AssertionError(f'{desc}: {c.z_reference_state()}, {c.last_status}, {sent[-8:]}')


def state():
    return c.z_reference_state()


def go():
    s = state()
    return c.return_z_reference(s['generation'], s['z'], s['saved'])


def save():
    s = state()
    return c.save_z_reference(s['generation'], s['z'])


def pos(z):
    return state()['can_save'] and abs(c.sim.pos[2] - z) < 0.001


try:
    assert c.connect_port(SIM_PORT)
    wait(lambda: c.board_settings.get(132) is not None and not c.busy, 'settings loaded')
    c.sim.speedup = 100
    assert not state()['can_save']
    c.home()
    wait(lambda: state()['can_save'], 'full homing and fresh Z')
    c.jog_z(-12, 300)
    wait(lambda: pos(-12), 'move Z to reference')
    n = len(sent)
    assert save() and state()['saved'] == -12 and len(sent) == n
    print('OK: save changes no controller command', flush=True)
    c.jog_z(5, 300)
    wait(lambda: pos(-7), 'jog away')
    c.jog(20, 25, 3000)
    wait(lambda: state()['can_return'] and abs(c.sim.pos[0] - 20) < .001, 'set independent XY')
    c.set_work_origin()
    wait(lambda: state()['can_return'] and c.sim.wco[:2] == [20., 25.], 'set XY work offset')
    c.send_line('G10 L20 P1 Z5')
    wait(lambda: state()['can_return'] and abs(c.sim.wco[2] + 12) < .001, 'change work Z offset')
    xy, offsets = c.sim.pos[:2], list(c.sim.wco)
    n = len(sent)
    assert go()
    wait(lambda: pos(-12) and state()['can_return'], 'return to machine Z despite work offsets')
    assert c.sim.pos[:2] == xy and c.sim.wco == offsets
    assert sent[n:] == ['M5 S0', '$J=G90 G21 G53 Z-12.000 F300'], sent[n:]
    assert not c.sim.laser and c.sim.power == 0
    print('OK: only M5 and machine-Z jog; XY and offsets unchanged, laser off', flush=True)
    c.home()
    wait(lambda: pos(0) and state()['can_return'], 'saved reference survives homing')
    assert go()
    wait(lambda: pos(-12), 'return after homing')
    messages.clear()
    c.soft_reset()
    wait(lambda: any(m.lower().startswith("grbl") for m in messages) and c.last_status.get("state") == "Idle",
         "controller reboot banner received")
    wait(lambda: not state()['homed'] and state()['saved'] == -12, 'reset preserves memory but invalidates homing')
    assert not state()['can_return']
    c.home()
    wait(lambda: pos(0) and state()['can_return'], 're-home after reset')
    assert go()
    wait(lambda: pos(-12), 'return after reset and homing')
    n = len(sent)
    c.clear_z_reference()
    assert state()['saved'] is None and not state()['can_return'] and len(sent) == n
    print('OK: clear does not send anything', flush=True)
    assert save()
    c.disconnect_port()
    assert state()['saved'] is None
    assert GrblController().z_reference_state()['saved'] is None
    print('OK: disconnect and new controller have empty memory', flush=True)
finally:
    c.disconnect_port()
