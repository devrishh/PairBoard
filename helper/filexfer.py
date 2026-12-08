"""File transfer over the Pairboard link: FB<name>|<size>, FC<base64 chunk>..., FE. Used in both directions."""
import base64
import binascii
import os
import re
from typing import Iterator, Optional

CHUNK = 32 * 1024
MAX_BYTES = 25 * 1024 * 1024
RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}
BS = chr(92)


def safe_name(name: str) -> str:
    """A plain file name: no folders, drive, control or Windows-forbidden characters, never a reserved device name."""
    name = name.replace(BS, "/").split("/")[-1]
    name = re.sub(r"^[A-Za-z]:", "", name)
    name = re.sub(r'[\x00-\x1f<>:"|?*]', "", name).strip(" .")
    if not name:
        return "file"
    if name.split(".")[0].upper() in RESERVED:
        name = "_" + name
    return name


def messages(path: str) -> Iterator[str]:
    """FB, FC..., FE messages for a file. Raises ValueError when it is over MAX_BYTES."""
    size = os.path.getsize(path)
    if size > MAX_BYTES:
        raise ValueError(f"file is over {MAX_BYTES // (1024 * 1024)} MB")
    yield f"FB{safe_name(os.path.basename(path))}|{size}"
    with open(path, "rb") as f:
        while True:
            block = f.read(CHUNK)
            if not block:
                break
            yield "FC" + base64.b64encode(block).decode("ascii")
    yield "FE"


def _unique(folder: str, name: str) -> str:
    stem, ext = os.path.splitext(name)
    path, n = os.path.join(folder, name), 1
    while os.path.exists(path):
        path = os.path.join(folder, f"{stem} ({n}){ext}")
        n += 1
    return path


class Incoming:
    """Receives one file at a time into a folder. feed() returns the saved path when a transfer completes."""

    def __init__(self, folder: str):
        self.folder = folder
        self._f = None
        self._path = None
        self._expected = self._got = 0

    def abort(self):
        if self._f:
            self._f.close()
            try:
                os.remove(self._path)
            except OSError:
                pass
        self._f = self._path = None
        self._expected = self._got = 0

    def feed(self, msg: str) -> Optional[str]:
        kind, body = msg[:2], msg[2:]
        if kind == "FB":
            self.abort()
            name, _, size = body.rpartition("|")
            try:
                expected = int(size)
            except ValueError:
                return None
            if not name or expected < 0 or expected > MAX_BYTES:
                return None
            os.makedirs(self.folder, exist_ok=True)
            self._path = _unique(self.folder, safe_name(name))
            self._f, self._expected, self._got = open(self._path, "wb"), expected, 0
        elif kind == "FC" and self._f:
            try:
                block = base64.b64decode(body, validate=True)
            except (binascii.Error, ValueError):
                self.abort()
                return None
            self._got += len(block)
            if self._got > self._expected:
                self.abort()
                return None
            self._f.write(block)
        elif kind == "FE" and self._f:
            path, ok = self._path, self._got == self._expected
            self._f.close()
            self._f = None
            if not ok:
                try:
                    os.remove(path)
                except OSError:
                    pass
                return None
            return path
        return None


def _size_text(n: int) -> str:
    return f"{n / (1024 * 1024):.1f} MB" if n >= 1024 * 1024 else f"{n / 1024:.1f} KB"


def parse_photos(text: str) -> list:
    """Phone's photo list ('id<TAB>name<TAB>size<TAB>date' lines, newest first) -> [(label, id, search)] for the picker."""
    items = []
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) != 4 or not parts[0].strip() or not parts[1].strip() or not parts[2].strip().isdigit():
            continue
        pid, name, size, date = (p.strip() for p in parts)
        items.append((f"{name}   {_size_text(int(size))}   {date}", pid, f"{name} {date}"))
    return items
