"""Minimal black cursor shown on the laptop while the mouse is locked to the phone: a dark circle with a
white hand that leans the way you move. Click-through and never takes focus. One tkinter thread."""
import ctypes
import queue
import threading

SIZE, KEY = 110, "#010101"
GLYPH = {"open": "✋", "point": "☝", "fist": "✊"}   # hand, index finger, fist


def _click_through(root):
    u = ctypes.windll.user32
    hwnd = u.GetParent(root.winfo_id()) or root.winfo_id()
    style = u.GetWindowLongW(hwnd, -20)
    u.SetWindowLongW(hwnd, -20, style | 0x80000 | 0x20 | 0x8000000 | 0x80)   # layered, transparent, no-activate, toolwindow


class Overlay:
    def __init__(self):
        self._q = queue.Queue()
        threading.Thread(target=self._run, daemon=True).start()

    def show(self, visible: bool, cx: int = 0, cy: int = 0):
        self._q.put(("show", visible, cx, cy))

    def move(self, vx: float, vy: float, hand: str):
        if self._q.qsize() < 4:            # drop frames rather than lag behind
            self._q.put(("move", vx, vy, hand))

    def _run(self):
        try:
            import tkinter as tk
            root = tk.Tk()
            root.overrideredirect(True)
            root.attributes("-topmost", True, "-transparentcolor", KEY)
            root.configure(bg=KEY)
            cv = tk.Canvas(root, width=SIZE, height=SIZE, bg=KEY, highlightthickness=0)
            cv.pack()
            cv.create_oval(14, 14, SIZE - 14, SIZE - 14, fill="#0a0a0a", outline="#3c3c3c", width=1)
            hand = cv.create_text(SIZE // 2, SIZE // 2 + 2, text=GLYPH["open"], fill="#f2f2f2", font=("Segoe UI Symbol", 28))
            root.update_idletasks()
            _click_through(root)
            root.withdraw()
            st = {"x": 0, "y": 0, "ox": 0.0, "oy": 0.0, "vx": 0.0, "vy": 0.0, "hand": "open", "on": False}

            def frame():
                try:
                    while True:
                        kind, a, b, c = self._q.get_nowait()
                        if kind == "show":
                            st["on"] = a
                            st.update(x=b, y=c, ox=0.0, oy=0.0, vx=0.0, vy=0.0)
                            root.deiconify() if a else root.withdraw()
                        else:
                            st["vx"], st["vy"], st["hand"] = a, b, c
                except queue.Empty:
                    pass
                if st["on"]:
                    # the circle leans towards the movement, then eases back to centre
                    st["ox"] += (max(-18, min(18, st["vx"] * 1.2)) - st["ox"]) * 0.35
                    st["oy"] += (max(-18, min(18, st["vy"] * 1.2)) - st["oy"]) * 0.35
                    st["vx"] *= 0.6; st["vy"] *= 0.6
                    root.geometry("+%d+%d" % (st["x"] - SIZE // 2 + st["ox"], st["y"] - SIZE // 2 + st["oy"]))
                    cv.itemconfigure(hand, text=GLYPH[st["hand"]], font=("Segoe UI Symbol", 24 if st["hand"] == "fist" else 28))
                root.after(16, frame)

            frame()
            root.mainloop()
        except Exception:
            pass     # the overlay is cosmetic; the mouse keeps working without it
