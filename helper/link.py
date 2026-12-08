"""TCP link to the phone: handshake, sender queue, keepalive. All socket I/O lives here, never in the key hook."""
import os
import queue
import socket
import threading
import time
from typing import Callable

from proto import Session

PING_EVERY, DEAD_AFTER, SEND_TIMEOUT = 5.0, 15.0, 5.0


class AuthError(Exception):
    """Phone did not accept the secret (or is not a Pairboard phone)."""


def _read_n(s: socket.socket, n: int) -> bytes:
    b = b""
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c:
            raise EOFError("closed")
        b += c
    return b


class Link:
    def __init__(self, ip: str, port: int, secret: str, on_lost: Callable[[], None],
                 on_message: Callable[[str], None] = None):
        self.ip, self.port, self.secret, self._on_lost = ip, port, secret, on_lost
        self._on_message = on_message
        self._q: "queue.Queue[str|None]" = queue.Queue()
        self._closed = threading.Event()
        self._lost_once = threading.Lock()
        self._last_rx = time.monotonic()

    def connect(self, timeout: float = 3.0):
        deadline = time.monotonic() + timeout
        s = socket.create_connection((self.ip, self.port), timeout=timeout)
        try:
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            s.settimeout(max(0.1, deadline - time.monotonic()))
            pn = _read_n(s, 16)
            ln = os.urandom(16)
            s.sendall(ln)
            self._se = Session(self.secret, pn, ln, True)
            s.sendall(self._se.seal("H"))
            try:
                n = int.from_bytes(_read_n(s, 4), "big")
                ok = self._se.open(_read_n(s, n)) == "OK"
            except (EOFError, ValueError, OSError):
                ok = False
            if not ok:
                raise AuthError("wrong secret or not a Pairboard phone")
        except BaseException:
            s.close()
            raise
        self._s = s
        s.settimeout(SEND_TIMEOUT)
        self._last_rx = time.monotonic()
        for fn in (self._sender, self._receiver, self._pinger):
            threading.Thread(target=fn, daemon=True).start()

    def send(self, msg: str):
        self._q.put(msg)

    def pending(self) -> int:
        """Messages queued but not yet sent (lets big transfers pace themselves)."""
        return self._q.qsize()

    def close(self):
        self._closed.set()
        self._q.put(None)
        try:
            self._s.close()
        except OSError:
            pass

    def _lost(self):
        if self._closed.is_set() or not self._lost_once.acquire(blocking=False):
            return
        self.close()
        self._on_lost()

    def _sender(self):
        try:
            while True:
                m = self._q.get()
                if m is None:
                    return
                self._s.sendall(self._se.seal(m))
        except OSError:
            self._lost()

    def _receiver(self):
        try:
            self._s.settimeout(None)
            while True:
                n = int.from_bytes(_read_n(self._s, 4), "big")
                m = self._se.open(_read_n(self._s, n))
                self._last_rx = time.monotonic()
                if m != "OK" and self._on_message:
                    self._on_message(m)
        except (EOFError, ValueError, OSError):
            self._lost()

    def _pinger(self):
        while not self._closed.wait(PING_EVERY):
            if time.monotonic() - self._last_rx > DEAD_AFTER:
                self._lost()
                return
            self._q.put("P")
