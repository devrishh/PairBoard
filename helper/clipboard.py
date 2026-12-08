"""Clipboard sync (text only). The caller drives poll() while phone mode is on; each side ignores text it just received."""
from typing import Callable, Optional

MAX = 50_000


class ClipboardSync:
    def __init__(self, send: Callable[[str], None], read: Callable[[], Optional[str]],
                 write: Callable[[str], None], seq: Callable[[], int]):
        self._send, self._read, self._write, self._seq = send, read, write, seq
        self.last: Optional[str] = None       # last text sent or received: never sent back
        self._seen = seq()

    @staticmethod
    def _ok(text) -> bool:
        return bool(text) and len(text) <= MAX

    def resync(self):
        """Treat whatever is on the clipboard now as already seen (used outside phone mode)."""
        self._seen = self._seq()

    def poll(self):
        n = self._seq()
        if n == self._seen:
            return
        self._seen = n
        text = self._read()
        if self._ok(text) and text != self.last:
            self.last = text
            self._send("Y" + text)

    def on_remote(self, text: str):
        if self._ok(text):
            self.last = text
            self._write(text)
            self._seen = self._seq()

    def push_now(self):
        text = self._read()
        if self._ok(text):
            self.last = text
            self._seen = self._seq()
            self._send("Y" + text)
