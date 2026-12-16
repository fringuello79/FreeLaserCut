# FreeLaserCut — extension for 0.23.7, GPL-3.0-or-later
"""Pure state tests, no Qt or machine required: python tests/test_z_reference.py."""
import sys
import time
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from freelasercut.z_reference import ZReference, configuration, OFF, MOVE

SETTINGS = {13: '0', 22: '1', 132: '80', 112: '500', 102: '250', 23: '3', 27: '1', 3: '2'}
CFG = configuration(SETTINGS)


class ZTests(unittest.TestCase):
    def setUp(self):
        self.r = ZReference()

    def report(self, z=0, state='Idle', n=2, power=0):
        for _ in range(n):
            self.r.status(f'<{state}|MPos:12,34,{z}|FS:0,{power}>', state, True, CFG)

    def home(self, z=0, ok=True):
        self.r.sent('$H', None)
        self.r.ack('$H', None, ok)
        self.report(z)

    def save(self, z=-10):
        self.home()
        self.report(z)
        self.assertTrue(self.r.save(CFG))

    def start(self, z=0, ok=True, power=0):
        self.report(z)
        self.assertTrue(self.r.begin_return(CFG))
        self.r.sent('M5 S0', OFF)
        self.r.ack('M5 S0', OFF, ok)
        self.report(z, power=power)

    def test_no_home(self):
        self.report(-10)
        self.assertFalse(self.r.save(CFG))

    def test_failed_home(self):
        self.home(ok=False)
        self.assertFalse(self.r.save(CFG))

    def test_home_requires_post_ack(self):
        self.r.sent('$H', None)
        self.report(-10)
        self.r.ack('$H', None, True)
        self.report(0, n=1)
        self.assertFalse(self.r.save(CFG))
        self.report(0, n=1)
        self.assertTrue(self.r.save(CFG))

    def test_zero_is_valid(self):
        self.save(0)
        self.assertEqual(self.r.saved[0], 0)

    def test_return_after_home(self):
        self.save()
        self.home()
        self.start()
        self.assertEqual(self.r.next_move(CFG), '$J=G90 G21 G53 Z-10.000 F300')
        self.assertTrue(self.r.moving)
        self.r.sent('$J=G90 G21 G53 Z-10.000 F300', MOVE)
        self.r.ack('jog', MOVE, True)
        self.report(-10, state='Jog')
        self.assertTrue(self.r.moving)
        self.report(-10)
        self.assertFalse(self.r.moving)
        self.assertIsNone(self.r.next_move(CFG))

    def test_reset_preserves_saved_but_blocks_until_home(self):
        self.save()
        self.r.invalidate()
        self.report()
        self.assertEqual(self.r.saved[0], -10)
        self.assertFalse(self.r.can_return(CFG))
        self.home()
        self.assertTrue(self.r.can_return(CFG))

    def test_changed_home_blocks_return(self):
        self.save()
        self.home(3)
        self.assertFalse(self.r.can_return(CFG))

    def test_alarm_blocks_return(self):
        self.save()
        self.report(state='Alarm')
        self.report()
        self.assertFalse(self.r.can_return(CFG))
        self.assertEqual(self.r.saved[0], -10)

    def test_rotary_clears(self):
        self.save()
        self.r.status('<Idle|MPos:0,0,0|FS:0,0>', 'Idle', True, CFG, True)
        self.assertIsNone(self.r.saved)
        self.assertFalse(self.r.can_return(CFG))

    def test_config_change_clears(self):
        self.save()
        self.r.sent('$132=60', None)
        self.assertIsNone(self.r.saved)

    def test_offset_changes_dont_change_saved(self):
        self.save()
        self.r.sent('G10 L20 P1 X0 Y0', None)
        self.r.ack('G10 L20 P1 X0 Y0', None, True)
        self.report(0)
        self.assertEqual(self.r.saved[0], -10)
        self.assertTrue(self.r.can_return(CFG))

    def test_missing_z_or_stale_blocks(self):
        self.save()
        self.r.status('<Idle|MPos:12,34|FS:0,0>', 'Idle', True, CFG)
        self.assertFalse(self.r.can_return(CFG))
        self.report()
        self.r.stamp = time.monotonic() - 3
        self.assertFalse(self.r.can_return(CFG))

    def test_work_position_requires_fresh_offset(self):
        self.r.sent('$H', None)
        self.r.ack('$H', None, True)
        for _ in range(2):
            self.r.status('<Idle|WPos:0,0,-12|FS:0,0>', 'Idle', True, CFG)
        self.assertFalse(self.r.save(CFG))
        for _ in range(2):
            self.r.status('<Idle|WPos:0,0,-12|WCO:0,0,12|FS:0,0>', 'Idle', True, CFG)
        self.assertTrue(self.r.save(CFG))
        self.assertEqual(self.r.saved[0], 0)

    def test_m5_error_or_power_blocks_move(self):
        self.save()
        self.start(ok=False)
        self.assertIsNone(self.r.next_move(CFG))
        self.start(power=100)
        self.assertIsNone(self.r.next_move(CFG))

    def test_competing_command_cancels(self):
        self.save()
        self.start()
        self.r.sent('G0 X20', None)
        self.report()
        self.assertIsNone(self.r.next_move(CFG))

    def test_movement_during_confirmation_blocks(self):
        self.save()
        self.start()
        self.report(-2)
        self.assertIsNone(self.r.next_move(CFG))

    def test_no_movement_at_target(self):
        self.save()
        self.start(-10)
        self.assertIsNone(self.r.next_move(CFG))

    def test_bad_config_and_bounds(self):
        self.save()
        self.report(500)
        self.assertFalse(self.r.can_return(CFG))
        self.assertIsNone(configuration({**SETTINGS, 13: '1'}))
        self.assertIsNone(configuration({**SETTINGS, 132: 'nan'}))
        self.assertIsNone(configuration({**SETTINGS, 112: '0'}))

    def test_new_session_empty(self):
        self.save()
        self.assertIsNone(ZReference().saved)
        self.r.invalidate(clear=True)
        self.assertIsNone(self.r.saved)


if __name__ == '__main__':
    unittest.main(verbosity=2)
