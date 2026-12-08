"""App picker shown on the laptop: type to filter the phone's apps, Enter opens the app on the phone."""
import ctypes
import queue
import re
import time
from typing import Callable


def parse_apps(text: str) -> list:
    """'label<TAB>package' lines -> [(label, package)] sorted by label, ignoring blank/bad lines."""
    apps = []
    for line in text.splitlines():
        label, tab, pkg = line.partition("\t")
        if tab and label.strip() and pkg.strip():
            apps.append((label.strip(), pkg.strip()))
    return sorted(apps, key=lambda a: a[0].lower())


def rank(query: str, search: str):
    """Match quality of a search string for a query: 0 prefix, 1 word prefix, 2 contains, 3 only in the
    text after the first line (package name); None = no match. Empty query matches everything as 0."""
    q = query.strip().lower()
    if not q:
        return 0
    head, _, rest = search.lower().partition("\n")
    if head.startswith(q):
        return 0
    if any(w.startswith(q) for w in re.split(r"[^\w]+", head)):
        return 1
    if q in head:
        return 2
    return 3 if q in rest else None


def run(apps: list, on_choose: Callable[[str], None], feed: "queue.Queue" = None,
        on_ready: Callable[[], None] = None) -> None:
    """App picker: blocking tkinter window; call from its own thread. Calls on_choose(package) on Enter.
    apps may start empty; lists put on feed later (as [(label, package)]) replace it."""
    run_list([(label, pkg, label + "\n" + pkg) for label, pkg in apps], on_choose, "Pairboard: open app on phone",
             feed=feed, on_ready=on_ready, to_items=lambda l: [(a, b, a + "\n" + b) for a, b in l],
             waiting="Loading apps from the phone...", timeout_msg="The phone did not answer. Is Pairboard connected?")


def run_list(items: list, on_choose: Callable[[str], None], title: str, font: str = "Segoe UI",
             stay_open_key: bool = False, feed: "queue.Queue" = None, on_ready: Callable[[], None] = None,
             to_items: Callable = None, waiting: str = "", timeout_msg: str = "") -> None:
    """Searchable list window. items = [(shown text, value, search text)]; Enter calls on_choose(value).
    With stay_open_key, Ctrl+Enter chooses without closing (for inserting several emoji).
    feed: queue of new item lists (converted by to_items); on_ready runs once the window has focus."""
    import tkinter as tk
    root = tk.Tk()
    root.title(title)
    root.attributes("-topmost", True)
    w, h = 420, 480
    root.geometry(f"{w}x{h}+{(root.winfo_screenwidth() - w) // 2}+{(root.winfo_screenheight() - h) // 3}")
    entry = tk.Entry(root, font=(font, 14))
    entry.pack(fill="x", padx=8, pady=8)
    status = tk.Label(root, anchor="w", fg="#666", font=("Segoe UI", 10))
    status.pack(side="bottom", fill="x", padx=8, pady=(0, 6))
    box = tk.Listbox(root, font=(font, 13), activestyle="none", exportselection=False)
    box.pack(fill="both", expand=True, padx=8, pady=(0, 4))
    shown = []
    items = list(items)
    started = time.monotonic()

    def refill(*_):
        q = entry.get()
        ranked = [(r, a) for a in items for r in [rank(q, a[2])] if r is not None]
        if q.strip():
            ranked.sort(key=lambda t: t[0])      # stable: ties keep list order
        shown[:] = [a for _, a in ranked][:500]
        box.delete(0, "end")
        for text, _value, _search in shown:
            box.insert("end", text)
        if shown:
            box.selection_set(0)
        status.config(text="" if shown or not feed else waiting if time.monotonic() - started < 8 else timeout_msg)
        if not shown and items and entry.get().strip():
            status.config(text="No match")

    def move(d):
        if not shown:
            return "break"
        cur = (box.curselection() or (0,))[0]
        new = max(0, min(len(shown) - 1, cur + d))
        box.selection_clear(0, "end"); box.selection_set(new); box.see(new)
        return "break"

    def choose(*_):
        if shown:
            on_choose(shown[(box.curselection() or (0,))[0]][1])
        root.destroy()

    def choose_keep(*_):
        if shown:
            on_choose(shown[(box.curselection() or (0,))[0]][1])
        return "break"

    entry.bind("<KeyRelease>", lambda e: refill() if e.keysym not in ("Up", "Down", "Return", "Escape") else None)
    entry.bind("<Down>", lambda e: move(1))
    entry.bind("<Up>", lambda e: move(-1))
    entry.bind("<Return>", choose)
    if stay_open_key:
        entry.bind("<Control-Return>", choose_keep)
    box.bind("<Double-Button-1>", choose)
    root.bind("<Escape>", lambda e: root.destroy())
    refill()

    def poll():
        try:
            while feed is not None:
                new = feed.get_nowait()
                items[:] = to_items(new) if to_items else new
                refill()
        except queue.Empty:
            pass
        if feed is not None and not shown and not items:
            refill()     # updates the waiting / timed-out message
        root.after(150, poll)

    def grab_focus():
        u = ctypes.windll.user32
        u.keybd_event(0x12, 0, 0, 0); u.keybd_event(0x12, 0, 2, 0)   # lets this process take the foreground
        u.SetForegroundWindow(int(root.frame(), 16))
        entry.focus_force()
        if on_ready:
            root.after(60, on_ready)

    root.after(30, grab_focus)
    root.after(150, poll)
    root.mainloop()
