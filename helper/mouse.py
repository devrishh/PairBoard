"""Laptop mouse -> phone pointer. Pure logic: while engaged the cursor is frozen at (cx, cy) and every
move event's offset from it is the real mouse movement. Clicks map to what a phone understands."""
import math
import threading
import time
from typing import Callable

HOLD_LONG, WHEEL_GAP, WHEEL_FORGET, WHEEL_QUIET = 0.5, 0.12, 0.4, 0.05
NOTCH, NOTCH_MIN, NOTCH_MAX = 120, 40, 4       # one wheel notch is 120; less than 40 is a touchpad twitch, not a scroll


def gain(speed: float) -> float:
    """Phone dp moved per laptop pixel. A slow hand gets fine control (0.25), a fast hand covers the phone (up to 1.0).
    The laptop screen is ~4x wider in pixels than the phone is in dp, so anything higher races across the corner."""
    return min(1.0, 0.25 + speed / 2500.0)


class MousePad:
    def __init__(self, send: Callable[[str], None], clock: Callable[[], float] = time.monotonic):
        self._send, self._clock = send, clock
        self.engaged = False
        self.cx = self.cy = 0
        self._dx = self._dy = 0
        self._rx = self._ry = 0.0     # sub-pixel remainder carried between sends
        self._last_take = 0.0
        self._moved_at = -9.0
        self.vx = self.vy = 0         # last movement sent (for the on-screen hand)
        self._down = {}
        self._wheel_at = -9.0         # when a scroll was last sent
        self._wheel_seen = -9.0       # when the wheel last turned
        self._wheel_acc = 0           # wheel movement not yet sent
        self._lock = threading.Lock()

    def engage(self, cx: int, cy: int):
        self.cx, self.cy, self._dx, self._dy, self.engaged = cx, cy, 0, 0, True
        self._rx = self._ry = 0.0
        self._last_take = self._clock()
        self._down.clear()

    def hand(self) -> str:
        """What the on-screen hand shows: fist while a button is held, pointing while moving, open otherwise."""
        if self._down:
            return "fist"
        return "point" if self._clock() - self._moved_at < 0.15 else "open"

    def handle(self, kind: str, x: int, y: int, data=None) -> bool:
        """Returns True to block the event from the laptop."""
        if not self.engaged:
            return False
        if kind == "move":
            with self._lock:
                self._dx += x - self.cx
                self._dy += y - self.cy
            return True
        if kind == "down":
            self._down[data] = self._clock()
            if data == "right":          # right button = press and hold, felt immediately
                self.flush()
                self._send("GLONG")
            return True
        if kind == "up":
            t = self._down.pop(data, None)
            if t is None:
                return False     # its press reached the laptop, so let the release through too
            if data == "left":
                self.flush()     # click lands where the dot is now, not where it was 10 ms ago
                self._send("GLONG" if self._clock() - t > HOLD_LONG else "GTAP")
            elif data == "middle":
                self._send("GHOME")
            return True
        if kind == "wheel":
            now = self._clock()
            if now - self._wheel_seen > WHEEL_FORGET:
                self._wheel_acc = 0                  # a leftover nudge from a while ago does not count
            self._wheel_seen = now
            self._wheel_acc += data
            self.flush_scroll()
            return True
        return False

    def flush_scroll(self):
        """Sends the wheel movement collected so far as one scroll of whole notches (wheel up = content moves down = positive).
        Called on every wheel event and from the sender loop, so a spin never waits for the next event."""
        now = self._clock()
        if now - self._wheel_at < WHEEL_GAP:
            return
        full = abs(self._wheel_acc) >= NOTCH
        if not full and not (abs(self._wheel_acc) >= NOTCH_MIN and now - self._wheel_seen >= WHEEL_QUIET):
            return                       # a touchpad swipe still arriving in small steps: wait until it adds up or stops
        notches = max(1, min(NOTCH_MAX, round(abs(self._wheel_acc) / NOTCH))) * (1 if self._wheel_acc > 0 else -1)
        self._wheel_acc = 0
        self._wheel_at = now
        self._send("GSCROLL%d" % notches)

    def take(self):
        """Movement collected since the last call as a phone message, or None."""
        now = self._clock()
        with self._lock:
            dx, self._dx, dy, self._dy = self._dx, 0, self._dy, 0
        dt = max(now - self._last_take, 0.004)
        self._last_take = now
        g = gain(math.hypot(dx, dy) / dt)
        self._rx += dx * g
        self._ry += dy * g
        ix, iy = int(self._rx), int(self._ry)      # whole pixels now, remainder next time
        self._rx -= ix
        self._ry -= iy
        self.vx, self.vy = ix, iy
        if ix or iy:
            self._moved_at = now
            return "P%d,%d" % (ix, iy)
        return None

    def flush(self):
        m = self.take()
        if m:
            self._send(m)
