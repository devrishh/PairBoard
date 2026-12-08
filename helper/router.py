"""Decides, per physical key event, whether to block it locally and what to send to the phone.

Pure logic (no Win32) so it is unit-testable. handle() returns True to BLOCK the key.
"""
from typing import Callable

SHIFT, CTRL, ALT, WIN = {0x10, 0xA0, 0xA1}, {0x11, 0xA2, 0xA3}, {0x12, 0xA4, 0xA5}, {0x5B, 0x5C}
CAPS, F12, RALT, LCTRL = 0x14, 0x7B, 0xA5, 0xA2
MODIFIERS = SHIFT | CTRL | ALT | WIN | {CAPS}
F11 = 0x7A
TAB = 0x09
NAMED = {0x08: "BACKSPACE", 0x0D: "ENTER", 0x09: "TAB", 0x25: "LEFT", 0x27: "RIGHT",
         0x26: "UP", 0x28: "DOWN", 0x2E: "DELETE", 0x24: "HOME", 0x23: "END"}
PHONE_BUTTONS = {0x26: "GVOLUP", 0x28: "GVOLDOWN", 0x4E: "GNOTIF", 0x51: "GQS", 0x53: "GSHOT",
                 0x4C: "GLOCK", 0x50: "GPOWER", 0x41: "GANSWER", 0x44: "GDECLINE"}   # Alt+key
CTRL_COMBOS = {0x41: "A", 0x43: "C", 0x56: "V", 0x58: "X", 0x5A: "Z"}


class Router:
    def __init__(self, send: Callable[[str], None], to_unicode: Callable, can_enable: Callable[[], bool] = None,
                 caps: bool = False, on_picker: Callable[[], None] = None,
                 on_emoji: Callable[[], None] = None, on_search: Callable[[], None] = None,
                 on_app: Callable[[int], None] = None, is_connected: Callable[[], bool] = None,
                 on_snippets: Callable[[], None] = None, on_send_file: Callable[[], None] = None,
                 on_photos: Callable[[], None] = None):
        self._send, self._uni, self._on_picker, self._on_emoji = send, to_unicode, on_picker, on_emoji
        self._on_search, self._on_app, self._on_snippets = on_search, on_app, on_snippets
        self._on_send_file, self._on_photos = on_send_file, on_photos
        self._connected = is_connected or (lambda: True)
        self.pointer_mode = False
        self.picker_open = False    # laptop keys pass through locally while the app picker has focus
        self.picker_wait = False    # picker is starting: swallow keys, send nothing to the phone
        self._can_enable = can_enable or (lambda: True)
        self.phone_mode = False
        self.caps = caps
        self._held = set()      # physical keys currently down (blocked or not)
        self._blocked = set()   # keys whose down we swallowed: their ups must be swallowed too
        self._local = set()     # keys whose down reached the laptop: their ups must reach it too

    def set_phone_mode(self, on: bool):
        if not on:
            self._set_pointer(False)
        self.phone_mode = on

    def connection_lost(self):
        self.phone_mode = False
        self.pointer_mode = False   # link is gone: nothing to tell the phone

    def _set_pointer(self, on: bool):
        self.pointer_mode = on      # keyboard pointer keys; the phone's dot follows phone mode (see main.refresh)

    def _any(self, group):
        return bool(self._held & group)

    def handle(self, vk: int, scan: int, down: bool) -> bool:
        if not down:
            self._held.discard(vk)
            if vk in self._blocked:
                self._blocked.discard(vk)
                return True
            self._local.discard(vk)
            return False

        first = vk not in self._held
        self._held.add(vk)

        # Toggle: Shift+Tab, or Ctrl+Alt+F12. Shift+Tab passes through untouched while there is no phone to switch to.
        plain_shift_tab = (vk == TAB and self._any(SHIFT) and not (self._any(CTRL) or self._any(ALT) or self._any(WIN))
                           and (self.phone_mode or self._connected()))
        if plain_shift_tab or (vk == F12 and self._any(CTRL) and self._any(ALT)):
            if first:
                if self.phone_mode:
                    self.set_phone_mode(False)
                elif self._can_enable():
                    self.set_phone_mode(True)
            self._blocked.add(vk)
            return True

        if vk == F11 and self.phone_mode and self._any(CTRL) and self._any(ALT):
            if first:
                self._set_pointer(not self.pointer_mode)
            self._blocked.add(vk)
            return True

        if vk == CAPS and first:
            self.caps = not self.caps

        if vk in self._local:            # autorepeat of a key already delivered locally
            return False
        if vk in self._blocked or (self.phone_mode and not self.picker_open):
            self._blocked.add(vk)
            if self.phone_mode and not self.picker_open and not self.picker_wait and vk not in MODIFIERS:
                self._dispatch(vk, scan, first)
            return True
        self._local.add(vk)
        return False

    def _dispatch(self, vk: int, scan: int, first: bool = True):
        altgr = RALT in self._held and LCTRL in self._held
        ctrl = self._any(CTRL) and not altgr
        alt = self._any(ALT) and not altgr
        shift = self._any(SHIFT)
        if self._any(WIN):
            return
        if alt:
            if not first:        # holding Alt+key must not repeat the shortcut
                return
            if vk == 0x73:
                self._send("GHOME")
            elif vk == 0x09:
                self._send("GRECENTS")
            elif vk == 0x20 and shift and self._on_picker:    # Alt+Shift+Space: app list picker
                self._on_picker()
            elif vk == 0x20 and self._on_search:              # Alt+Space: phone home-screen search
                self._on_search()
            elif 0x31 <= vk <= 0x39 and self._on_app:         # Alt+1..9: open the app set in shortcuts.json
                self._on_app(vk - 0x30)
            elif vk in PHONE_BUTTONS:
                self._send(PHONE_BUTTONS[vk])
            elif vk == 0x25:
                self._send("GSWIPE_RIGHT")                   # Alt+Left: swipe right (previous page)
            elif vk == 0x27:
                self._send("GSWIPE_LEFT")                    # Alt+Right: swipe left (next page)
            elif vk == 0x46 and self._on_send_file:           # Alt+F: send a file to the phone
                self._on_send_file()
            elif vk == 0x47 and self._on_photos:              # Alt+G: get a photo from the phone
                self._on_photos()
            elif vk == 0x54 and shift and self._on_snippets:  # Alt+Shift+T: text snippets
                self._on_snippets()
            elif vk == 0x54:                                  # Alt+T: typing on = put the cursor in the phone's text box
                self._send("GFOCUS")
            elif vk == 0x45 and self._on_emoji:
                self._on_emoji()
            return
        if vk == 0x1B:
            self._send("GBACK")
            return
        if vk in (0x21, 0x22):
            self._send("GSWIPE_DOWN" if vk == 0x21 else "GSWIPE_UP")
            return
        if self.pointer_mode:
            self._pointer_key(vk, ctrl, shift)
            return
        if ctrl:
            if vk in CTRL_COMBOS:
                self._send("C" + CTRL_COMBOS[vk])
            return
        if vk == 0x0D and shift:
            self._send("KNEWLINE")
            return
        if vk in NAMED:
            self._send("K" + NAMED[vk])
            return
        mods = set()
        if self._any(SHIFT):
            mods.add("shift")
        if self.caps:
            mods.add("caps")
        if altgr:
            mods.add("altgr")
        ch = self._uni(vk, scan, frozenset(mods))
        if ch and ch.isprintable():
            self._send("T" + ch)

    def _pointer_key(self, vk: int, ctrl: bool, shift: bool):
        step = 48 if shift else 12
        move = {0x25: (-step, 0), 0x27: (step, 0), 0x26: (0, -step), 0x28: (0, step)}
        if vk in move:
            self._send("P%d,%d" % move[vk])
        elif vk in (0x0D, 0x20):      # Enter or Space = click; Ctrl = double, Shift = long press
            self._send("GDOUBLE" if ctrl else "GLONG" if shift else "GTAP")
        elif vk == 0x08:
            self._send("GBACK")
        elif vk == 0x54 and not ctrl and not shift:   # T = back to typing
            self._set_pointer(False)
