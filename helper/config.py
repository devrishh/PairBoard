import json
import os
import re

_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_HOST = re.compile(rf"^({_LABEL}(?:\.{_LABEL})*)(?::(\d+))?$")
_IPV4 = re.compile(r"(?<![\d.])((?:\d{1,3}\.){3}\d{1,3})(?::(\d{1,5}))?(?![\d.])")
DEFAULT_PORT = 47800


def parse_address(text: str):
    """(host, port) from what the user typed. Accepts ip or name, with an optional :port; if a whole sentence was pasted
    ('Address: 192.168.1.23:47800 Secret: ...'), the IPv4 address inside it. Raises ValueError for anything else."""
    text = text.strip()
    m = _HOST.match(text) if len(text) <= 253 else None
    if not m and re.search(r"\s", text):
        m = _IPV4.search(text)
    if not m:
        raise ValueError("that does not look like an address: type the phone's address as shown in the app, e.g. 192.168.1.23:47800")
    host, port = m.group(1), int(m.group(2) or DEFAULT_PORT)
    if re.fullmatch(r"[\d.]+", host) and not (host.count(".") == 3 and all(int(o) <= 255 for o in host.split("."))):
        raise ValueError("that is not a valid IP address")
    if not 1 <= port <= 65535:
        raise ValueError("the port must be between 1 and 65535")
    return host, port


def path() -> str:
    return os.environ.get("PAIRBOARD_CONFIG") or os.path.join(os.environ["APPDATA"], "Pairboard", "config.json")


def load():
    try:
        with open(path(), encoding="utf-8") as f:
            d = json.load(f)
        if not {"ip", "port", "secret"} <= set(d):
            return None
        parse_address(f"{d['ip']}:{d['port']}")          # a saved address that cannot work is asked for again, not retried forever
        return d
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def save(d: dict):
    os.makedirs(os.path.dirname(path()), exist_ok=True)
    with open(path(), "w", encoding="utf-8") as f:
        json.dump(d, f)


def merge(cur: dict, addr: str, secret: str) -> dict:
    """New config from typed answers; a blank answer keeps the saved value. Raises ValueError if unusable."""
    from proto import parse_secret
    d = dict(cur or {})
    addr = addr.strip()
    if addr:
        d["ip"], d["port"] = parse_address(addr)
    secret = secret.strip().replace(" ", "").upper()
    if secret:
        d["secret"] = secret
    if not {"ip", "port", "secret"} <= set(d) or not d["ip"]:
        raise ValueError("address and secret are both needed the first time")
    parse_secret(d["secret"])
    return d
