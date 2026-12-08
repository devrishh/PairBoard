"""Pairboard helper: Ctrl+Alt+F12 sends this laptop's keyboard to the paired Android phone."""
import atexit
import ctypes
import msvcrt
import os
import queue
import subprocess
import sys
import threading
import time

import pystray
from PIL import Image, ImageDraw

import config
import emoji
import filexfer
import picker
import shortcuts
import winkeys
from link import AuthError, Link
from clipboard import ClipboardSync
from mouse import MousePad
from proto import parse_secret
from router import Router

COLORS = {"laptop": (46, 160, 67), "phone": (240, 136, 30), "pointer": (40, 110, 230), "off": (130, 130, 130)}


def icon_image(state: str) -> Image.Image:
    im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((6, 6, 58, 58), fill=COLORS[state])
    return im


def pair_prompt(cur: dict = None) -> dict:
    """Asks for address and secret; Enter on either keeps the saved value. Saves and returns the result."""
    print("Pairboard setup. The phone app shows its address and secret." + (" Press Enter to keep a saved value." if cur else ""))
    while True:
        saved = f" [{cur['ip']}:{cur['port']}]" if cur else ""
        addr = input(f"Phone address{saved} (port 47800 is assumed): ")
        secret = input("Secret, 16 characters" + (" [saved]" if cur else "") + ": ")
        try:
            d = config.merge(cur, addr, secret)
        except ValueError as e:
            print("Try again:", e)
            continue
        config.save(d)
        return d


def offer_change(cfg: dict) -> dict:
    """At startup (real console only): 3 seconds to press C to change the saved address or secret."""
    if not (sys.stdin and sys.stdin.isatty()):
        return cfg
    print(f"Pairing with {cfg['ip']}:{cfg['port']}. Press C within 3 seconds to change address or secret.")
    end = time.monotonic() + 3
    while time.monotonic() < end:
        if msvcrt.kbhit() and msvcrt.getwch().lower() == "c":
            return pair_prompt(cfg)
        time.sleep(0.05)
    return cfg


BANNER = """
Pairboard is running. You can minimize this window.

  Tray icon     green = laptop   orange = phone   blue = pointer   grey = disconnected

  Shift+Tab     switch between laptop and phone   (backup: Ctrl+Alt+F12)
  Ctrl+Alt+F11  pointer by arrow keys

  Phone mode
    Mouse       move = pointer, click = tap, right-hold = press and hold, wheel = scroll
    Alt+T       typing on (caret into the phone text box)
    Alt+Space   search apps on the phone, then Enter
    Alt+1..9    your apps (shortcuts.json)
    Alt+Left/Right   swipe          Alt+Shift+Space   app list
    Alt+E       emoji               Alt+Shift+T       snippets
    Alt+F       send a file         Alt+G             photos from the phone
"""

def main():
    winkeys.kernel32.CreateMutexW(None, False, os.environ.get("PAIRBOARD_MUTEX", r"Local\PairboardHelper"))
    if ctypes.get_last_error() == 183:
        print("Pairboard is already running.")
        return
    winkeys.restore_cursors()     # in case a previous run died while the cursor was hidden
    atexit.register(winkeys.restore_cursors)
    cfg = config.load()
    cfg = offer_change(cfg) if cfg else pair_prompt()
    state = {"link": None, "msg": "connecting"}
    searching = threading.Lock()
    pad = MousePad(lambda m: state["link"] and state["link"].send(m))
    saved_cursor = []
    clip = ClipboardSync(lambda m: state["link"] and state["link"].send(m), winkeys.clipboard_read,
                         winkeys.clipboard_write, winkeys.clipboard_seq)
    inbox = filexfer.Incoming(os.path.join(os.path.expanduser("~"), "Downloads", "Pairboard"))
    icon = None

    def refresh():
        phone_state = "pointer" if router.pointer_mode else "phone" if router.phone_mode else "laptop"
        if state["link"] and state.get("dot") != router.phone_mode:       # the phone's pointer dot = phone mode
            state["dot"] = router.phone_mode
            state["link"].send("GPTR_SHOW" if router.phone_mode else "GPTR_HIDE")
        if state["link"] and state.get("sent_mode") != phone_state:
            state["sent_mode"] = phone_state
            state["link"].send("M" + phone_state)
            if phone_state != "laptop" and not state.get("pushed"):
                clip.push_now()            # after M, so the phone already accepts it: laptop clipboard is ready to paste
            state["pushed"] = phone_state != "laptop"
        mode = "pointer" if router.pointer_mode else "phone" if router.phone_mode else ("laptop" if state["link"] else "off")
        if icon:
            icon.icon = icon_image(mode)
            icon.title = f"Pairboard: {mode} ({state['msg']})"

    def notify(text):
        state["msg"] = text
        if icon:
            try:
                icon.notify(text, "Pairboard")
            except Exception:
                pass
        refresh()

    def on_lost():
        state["link"] = None
        inbox.abort()                      # a half-received file is deleted, never left behind
        was_phone = router.phone_mode
        router.connection_lost()
        mouse_sync()
        notify("phone connection lost - keyboard is back on the laptop" if was_phone else "disconnected")

    def can_enable():
        if state["link"] is None:
            threading.Thread(target=notify, args=("not connected to the phone",), daemon=True).start()
            return False
        return True

    def mouse_sync():
        """Phone mode captures the laptop mouse: freeze the cursor mid-screen, put it back afterwards."""
        if router.phone_mode and not pad.engaged:
            saved_cursor[:] = [winkeys.cursor_pos()]
            pad.engage(*winkeys.screen_center())
            winkeys.set_cursor(pad.cx, pad.cy)
            winkeys.hide_cursors()
        elif not router.phone_mode and pad.engaged:
            pad.engaged = False
            winkeys.restore_cursors()
            winkeys.set_cursor(*saved_cursor[0])

    def on_mouse(kind, x, y, data):
        return pad.handle(kind, x, y, data)

    def clipboard_loop():
        while True:
            if router.phone_mode and state["link"]:
                clip.poll()
            else:
                clip.resync()          # copies made outside phone mode are never shared
            time.sleep(0.25)

    def mouse_sender():
        while True:
            pad.flush_scroll()
            m = pad.take()
            if m and state["link"]:
                state["link"].send(m)
            time.sleep(0.01)

    def on_key(vk, scan, down):
        before = (router.phone_mode, router.pointer_mode)
        blocked = router.handle(vk, scan, down)
        if (router.phone_mode, router.pointer_mode) != before:
            mouse_sync()
            threading.Thread(target=refresh, daemon=True).start()
        return blocked

    def ready():
        router.picker_open, router.picker_wait = True, False

    def show(run):
        """Runs a picker window; keys are swallowed until it has focus, then pass to it locally."""
        try:
            run()
        except Exception as e:
            notify(f"picker failed: {e}")
        finally:
            router.picker_open = router.picker_wait = False
            state["feed"] = None

    def run_steps(steps):
        """Sends (message, wait-after-seconds) steps to the phone, one sequence at a time."""
        if not searching.acquire(blocking=False):
            return

        def go():
            try:
                for msg, wait in steps:
                    if not state["link"]:
                        return
                    state["link"].send(msg)
                    time.sleep(wait)
            finally:
                searching.release()
        threading.Thread(target=go, daemon=True).start()

    # Home, then drag down on the home page: that opens the launcher's search bar.
    SEARCH = (("GHOME", 0.6), ("GSWIPE_DOWN", 0.4))

    def open_search():
        run_steps(SEARCH)

    def open_app(n):
        name = shortcuts.load()["apps"].get(str(n))
        if not name:
            return
        # Direct launch (A<package>) is blocked on some phones, so search the home screen by name instead.
        run_steps(SEARCH[:1] + (("GSWIPE_DOWN", 1.0), ("T" + name, 0.6), ("KENTER", 0.4)))

    def open_snippets():
        if router.picker_open or router.picker_wait:
            return
        router.picker_wait = True
        items = [(t.replace(chr(10), " "), t, t) for t in shortcuts.load()["snippets"]]
        threading.Thread(target=show, daemon=True, args=(lambda: picker.run_list(
            items, lambda t: state["link"] and state["link"].send("T" + t), "Pairboard: snippets", on_ready=ready),)).start()

    def stream_file(path):
        lk = state["link"]
        try:
            name = os.path.basename(path)
            print(f"Sending {name} to the phone...")
            for m in filexfer.messages(path):
                if state["link"] is not lk or not router.phone_mode:
                    print("Transfer stopped: phone mode ended or the phone disconnected.")
                    return
                while lk.pending() > 40:      # let the link drain instead of queueing a whole file
                    time.sleep(0.02)
                lk.send(m)
            print(f"Sent {name}.")
        except (ValueError, OSError) as e:
            print(f"Could not send: {e}")

    def choose_and_send():
        from tkinter import Tk, filedialog
        root = Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        u = ctypes.windll.user32
        u.keybd_event(0x12, 0, 0, 0); u.keybd_event(0x12, 0, 2, 0)      # lets the dialog take the foreground
        ready()
        path = filedialog.askopenfilename(parent=root, title="Pairboard: send a file to the phone")
        root.destroy()
        if path:
            threading.Thread(target=stream_file, args=(path,), daemon=True).start()

    def send_file():
        if state["link"] and not (router.picker_open or router.picker_wait):
            router.picker_wait = True
            threading.Thread(target=show, daemon=True, args=(choose_and_send,)).start()

    def get_photos():
        if state["link"] and not (router.picker_open or router.picker_wait):
            print("Asking the phone for recent photos...")
            state["link"].send("RL")

    def show_photos(text):
        items = filexfer.parse_photos(text)
        if not items:
            print("No photos came back. In the Pairboard app, Setup, allow photo access.")
            return
        if router.picker_open or router.picker_wait:
            return
        router.picker_wait = True
        threading.Thread(target=show, daemon=True, args=(lambda: picker.run_list(
            items, lambda pid: state["link"] and state["link"].send("RG" + pid), "Pairboard: photos on the phone",
            on_ready=ready),)).start()

    def request_apps():
        if state["link"] and not (router.picker_open or router.picker_wait):
            router.picker_wait = True
            state["link"].send("L")
            q = state["feed"] = queue.Queue()
            threading.Thread(target=show, daemon=True, args=(lambda: picker.run(
                state.get("apps", []), lambda pkg: state["link"] and state["link"].send("A" + pkg), q, ready),)).start()

    def request_emoji():
        if not (router.picker_open or router.picker_wait):
            router.picker_wait = True
            threading.Thread(target=show, daemon=True, args=(lambda: picker.run_list(
                emoji.items(), lambda ch: state["link"] and state["link"].send("T" + ch),
                "Pairboard: emoji (Ctrl+Enter keeps this open)", font="Segoe UI Emoji", stay_open_key=True,
                on_ready=ready),)).start()

    def on_message(m):
        if m.startswith("RL"):
            show_photos(m[2:])
        elif m.startswith("F") and not router.phone_mode:
            inbox.abort()                  # phone mode ended mid-transfer
        elif m.startswith("F"):
            saved = inbox.feed(m)
            if saved:
                print(f"Received {saved}")
                subprocess.Popen(["explorer", "/select," + saved])
        if m.startswith("Y") and router.phone_mode:
            clip.on_remote(m[1:])
        if m.startswith("L"):
            apps = picker.parse_apps(m[1:])
            if apps:
                state["apps"] = apps
            if state.get("feed"):
                state["feed"].put(apps)

    router = Router(lambda m: state["link"] and state["link"].send(m), winkeys.to_unicode,
                    can_enable=can_enable, caps=winkeys.caps_on(), on_picker=request_apps, on_emoji=request_emoji,
                    on_search=open_search, on_app=open_app, on_snippets=open_snippets, on_send_file=send_file, on_photos=get_photos,
                    is_connected=lambda: state["link"] is not None)

    def status(text):
        if state["msg"] != text:
            print(text)
        state["msg"] = text

    def connector():
        while True:
            if state["link"] is None:
                lk = Link(cfg["ip"], cfg["port"], cfg["secret"], on_lost, on_message)
                try:
                    lk.connect()
                    state["link"] = lk
                    state["sent_mode"] = state["dot"] = state["pushed"] = None
                    status("connected to the phone")
                    refresh()
                except AuthError:
                    status("wrong secret - right-click the tray icon, Change address / secret")
                    refresh()
                except OSError:
                    status("phone not reachable - same Wi-Fi? Pairboard app open?")
                    refresh()
                except Exception as e:      # never let one odd failure end the reconnect loop
                    status(f"cannot connect ({type(e).__name__}) - right-click the tray icon, Change address / secret")
                    refresh()
            time.sleep(5)

    def repair(*_):
        def run():
            router.connection_lost()
            mouse_sync()
            if state["link"]:
                state["link"].close()
                state["link"] = None
            cfg.update(pair_prompt(cfg))
        threading.Thread(target=run, daemon=True).start()

    def quit_(*_):
        icon.stop(); winkeys.stop()

    icon = pystray.Icon("pairboard", icon_image("off"), "Pairboard", pystray.Menu(
        pystray.MenuItem(lambda _: "Phone mode: Ctrl+Alt+F12", None, enabled=False),
        pystray.MenuItem("Change address / secret (type in the console window)", repair),
        pystray.MenuItem("Quit", quit_)))
    icon.run_detached()
    threading.Thread(target=connector, daemon=True).start()
    print(BANNER.rstrip())
    threading.Thread(target=mouse_sender, daemon=True).start()
    threading.Thread(target=clipboard_loop, daemon=True).start()
    winkeys.install(on_key, on_mouse)


if __name__ == "__main__":
    main()
