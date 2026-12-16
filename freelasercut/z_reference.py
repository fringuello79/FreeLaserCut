# FreeLaserCut — extension for 0.23.7, GPL-3.0-or-later
"""Session-only reference for a motorised Z axis, in machine millimetres.

No work offsets, controller settings or project files are written. A caller must
confirm that the actual Z axis was homed and that the path is clear. All state
methods are called with the controller queue lock held.
"""
import math
import time

MAX_AGE = 1.0
TOL = 0.05
OFF = "z_reference_off"
MOVE = "z_reference_move"


def number(value):
    try:
        v = float(value)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def configuration(settings):
    # $13: report units; $22: homing; $132: Z travel; $112: Z rate.
    vals = tuple(number(settings.get(k)) for k in (13, 22, 132, 112, 102, 23, 27, 3))
    if any(v is None for v in vals) or vals[0] != 0 or vals[1] < 1 or min(vals[2:5]) <= 0:
        return None
    return vals


class ZReference:
    def __init__(self):
        self.saved = None  # (machine Z, homing Z, configuration)
        self.generation = 0
        self.invalidate()

    def invalidate(self, clear=False):
        if clear:
            self.saved = None
        self.generation += 1
        self.home = None
        self.home_wait = False
        self.home_command = False
        self.request = None
        self.moving = False
        self.offset = None
        self.idle_count = 0
        self.z = None
        self.stamp = 0.0
        self.laser_off = False
        self.failed = False

    def cancel_request(self):
        if self.request is not None:
            self.failed = True
        self.request = None

    def expire(self):
        if self.request is not None and time.monotonic() - self.request[3] > 8:
            self.cancel_request()

    def sent(self, line, tag):
        self.idle_count = 0
        self.z = None
        self.offset = None  # do not trust a cached work offset across commands
        cmd = line.upper().replace(" ", "")
        if cmd.startswith("$H") or cmd.startswith("$RST") or (cmd.startswith("$") and "=" in cmd and not cmd.startswith("$J=")):
            self.invalidate(clear=not cmd.startswith("$H"))
            self.home_command = cmd == "$H"
        elif tag not in (OFF, MOVE):
            self.cancel_request()  # a competing operation cancels an unstarted return
            if self.home_wait or self.home_command:
                self.home_wait = self.home_command = False

    def ack(self, line, tag, ok):
        self.idle_count = 0  # require fresh Idle reports AFTER the acknowledgement
        self.z = None
        self.offset = None
        if line.upper().replace(" ", "") == "$H":
            self.home_wait = bool(ok and self.home_command)
            self.home_command = False
        if tag == OFF and self.request is not None:
            if ok:
                self.request = (self.request[0], self.request[1], True, self.request[3], self.request[4])
            else:
                self.cancel_request()
        if tag == MOVE and not ok:
            self.moving = False
            self.failed = True

    def status(self, raw, state, queues_empty, config, rotary=False):
        """Consume only actual reported Z (not parse_status's guessed zero WCO)."""
        if rotary or state == "Alarm":
            self.invalidate(clear=rotary)
            return
        self.expire()
        if state != "Idle":
            self.cancel_request()
        fields = dict(p.split(":", 1) for p in raw.strip("<>").split("|")[1:] if ":" in p)

        def axis(key):
            coords = fields.get(key, "").split(",")
            return number(coords[2]) if len(coords) >= 3 else None

        m, w, offset = axis("MPos"), axis("WPos"), axis("WCO")
        if offset is not None:
            self.offset = offset
        elif m is not None and w is not None:
            self.offset = m - w
        self.z = m if m is not None else (w + self.offset if w is not None and self.offset is not None else None)
        if self.z is not None and not math.isfinite(self.z):
            self.z = None
        self.stamp = time.monotonic()
        if state == "Idle" and queues_empty and self.z is not None:
            self.idle_count += 1
        else:
            self.idle_count = 0
        if self.home_wait and self.idle_count >= 2 and config is not None:
            self.home = (self.z, config)
            self.home_wait = False
        if self.moving and self.idle_count >= 2:
            self.moving = False
            self.failed = self.saved is None or abs(self.z - self.saved[0]) > TOL
        # Power must be reported as zero before issuing a return, after M5 ack.
        fs = fields.get("FS", "").split(",")
        self.laser_off = (len(fs) >= 2 and number(fs[1]) == 0 and not any(c in fields.get("A", "") for c in "SC"))

    def ready(self, config):
        return (config is not None and self.home is not None and self.home[1] == config
                and self.z is not None and self.idle_count >= 2 and time.monotonic() - self.stamp <= MAX_AGE
                and abs(self.z - self.home[0]) <= config[2] + TOL and not self.moving)

    def can_return(self, config):
        if not self.ready(config) or self.saved is None:
            return False
        target, old_home, old_config = self.saved
        return (old_config == config and abs(old_home - self.home[0]) <= TOL
                and abs(target - self.home[0]) <= config[2] + TOL and abs(target - self.z) <= config[2] + TOL)

    def save(self, config):
        if not self.ready(config) or self.request is not None:
            return False
        self.saved = (self.z, self.home[0], config)
        self.failed = False
        return True

    def begin_return(self, config):
        if not self.can_return(config) or self.request is not None:
            return False
        self.failed = False
        self.request = (self.saved, self.generation, False, time.monotonic(), self.z)
        return True

    def next_move(self, config):
        """Only after M5 was acknowledged and two new Idle reports were received."""
        if self.request is None or not self.request[2] or self.idle_count < 2:
            return None
        saved, generation, _, _, start = self.request
        self.request = None
        if generation != self.generation or saved != self.saved or not self.can_return(config) or not self.laser_off or abs(self.z - start) > 0.001:
            self.failed = True
            return None
        target = saved[0]
        if abs(target - self.z) <= 0.001:
            return None
        self.moving = True
        return f"$J=G90 G21 G53 Z{target:.3f} F{min(config[3], 300):.0f}"
