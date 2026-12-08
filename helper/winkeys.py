"""Win32 low-level keyboard hook and layout-aware key -> text conversion (ctypes, no deps)."""
import ctypes
import os
import threading
import time
from ctypes import wintypes
from typing import Callable

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WH_KEYBOARD_LL, WM_QUIT = 13, 0x0012
LLKHF_INJECTED = 0x10
HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = ctypes.c_void_p
user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
user32.GetKeyboardLayout.argtypes = [wintypes.DWORD]
user32.GetKeyboardLayout.restype = ctypes.c_void_p
user32.ToUnicodeEx.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.LPWSTR,
                               ctypes.c_int, wintypes.UINT, ctypes.c_void_p]
user32.ToUnicodeEx.restype = ctypes.c_int
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


def caps_on() -> bool:
    return bool(user32.GetKeyState(0x14) & 1)


def to_unicode(vk: int, scan: int, mods: frozenset) -> str:
    """Character this key produces under the foreground window's layout with the given modifiers."""
    st = (ctypes.c_ubyte * 256)()
    if "shift" in mods:
        st[0x10] = 0x80
    if "caps" in mods:
        st[0x14] = 1
    if "altgr" in mods:
        st[0x11] = st[0x12] = 0x80
    tid = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
    buf = ctypes.create_unicode_buffer(8)
    n = user32.ToUnicodeEx(vk, scan, st, buf, 8, 0x4, user32.GetKeyboardLayout(tid))
    return buf.value[:n] if n > 0 else ""


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long), ("mouseData", wintypes.DWORD),
                ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


_MOUSE = {0x200: ("move", None), 0x201: ("down", "left"), 0x202: ("up", "left"), 0x204: ("down", "right"),
          0x205: ("up", "right"), 0x207: ("down", "middle"), 0x208: ("up", "middle"), 0x20A: ("wheel", None)}


CF_UNICODETEXT = 13
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = ctypes.c_void_p
user32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
user32.SetClipboardData.restype = ctypes.c_void_p
user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]


def _open_clipboard() -> bool:
    for _ in range(5):          # another program may hold it for a moment
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.02)
    return False


def clipboard_seq() -> int:
    return user32.GetClipboardSequenceNumber()


def clipboard_read():
    """Clipboard text, or None when it holds something else (image, files) or is busy."""
    if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT) or not _open_clipboard():
        return None
    try:
        h = user32.GetClipboardData(CF_UNICODETEXT)
        p = kernel32.GlobalLock(h) if h else None
        if not p:
            return None
        try:
            return ctypes.wstring_at(p)
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


def clipboard_write(text: str):
    if not _open_clipboard():
        return
    try:
        user32.EmptyClipboard()
        data = text.encode("utf-16-le") + b"\x00\x00"
        h = kernel32.GlobalAlloc(0x0002, len(data))      # GMEM_MOVEABLE
        p = kernel32.GlobalLock(h)
        ctypes.memmove(p, data, len(data))
        kernel32.GlobalUnlock(h)
        user32.SetClipboardData(CF_UNICODETEXT, h)       # the clipboard owns the memory now
    finally:
        user32.CloseClipboard()


def cursor_pos():
    p = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def set_cursor(x: int, y: int):
    user32.SetCursorPos(int(x), int(y))


_CURSORS = (32512, 32513, 32514, 32515, 32516, 32642, 32643, 32644, 32645, 32646, 32648, 32649, 32650)


def hide_cursors():
    """Blank every system cursor shape; restore_cursors() must follow."""
    and_mask, xor_mask = (ctypes.c_ubyte * 128)(*([0xFF] * 128)), (ctypes.c_ubyte * 128)()
    for cid in _CURSORS:
        blank = user32.CreateCursor(None, 0, 0, 32, 32, and_mask, xor_mask)
        user32.SetSystemCursor(blank, cid)     # the system takes ownership of the handle


def restore_cursors():
    user32.SystemParametersInfoW(0x57, 0, None, 0)    # SPI_SETCURSORS: reload the user's own cursors


def screen_center():
    return user32.GetSystemMetrics(0) // 2, user32.GetSystemMetrics(1) // 2


_tid = None
_hook = None
_mhook = None
_proc = None
_mproc = None  # keep a reference or the callback is garbage-collected


def install(on_key: Callable[[int, int, bool], bool], on_mouse: Callable = None):
    """Install the hook and pump messages on the calling thread until stop()."""
    global _tid, _hook, _proc, _mhook, _mproc
    accept_injected = os.environ.get("PAIRBOARD_ACCEPT_INJECTED") == "1"

    def proc(n, wparam, lparam):
        if n >= 0:
            k = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            if accept_injected or not (k.flags & LLKHF_INJECTED):
                try:
                    if on_key(k.vkCode, k.scanCode, wparam in (0x100, 0x104)):
                        return 1
                except Exception:
                    pass  # never block keys because of a bug
        return user32.CallNextHookEx(None, n, wparam, lparam)

    _proc = HOOKPROC(proc)
    _tid = kernel32.GetCurrentThreadId()
    _hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, _proc, kernel32.GetModuleHandleW(None), 0)
    if not _hook:
        raise OSError(ctypes.get_last_error(), "SetWindowsHookExW failed")
    if on_mouse:
        def mproc(n, wparam, lparam):
            if n >= 0 and wparam in _MOUSE:
                m = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                if accept_injected or not (m.flags & 1):
                    kind, data = _MOUSE[wparam]
                    if kind == "wheel":
                        data = ctypes.c_short(m.mouseData >> 16).value
                    try:
                        if on_mouse(kind, m.x, m.y, data):
                            return 1
                    except Exception:
                        pass  # never freeze the mouse because of a bug
            return user32.CallNextHookEx(None, n, wparam, lparam)
        _mproc = HOOKPROC(mproc)
        _mhook = user32.SetWindowsHookExW(14, _mproc, kernel32.GetModuleHandleW(None), 0)   # WH_MOUSE_LL
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
    user32.UnhookWindowsHookEx(_hook)
    if _mhook:
        user32.UnhookWindowsHookEx(_mhook)


def stop():
    if _tid:
        user32.PostThreadMessageW(_tid, WM_QUIT, 0, 0)
