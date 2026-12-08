import os, sys
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from proto import Session, new_secret, parse_secret

SECRET = "ABCDEFGHIJKLMNOP"
PN, LN = bytes(range(16)), bytes(range(16, 32))
KEY_HEX = "e172dd0c9238897a6a0a7fcad0722716ac4e02eabe7f51b3748f681e83ece781"


def pair():
    return Session(SECRET, PN, LN, True), Session(SECRET, PN, LN, False)


def body(frame):
    return frame[4:]


def test_key_vector():
    assert KEY_HEX is not None and Session(SECRET, PN, LN, True).key.hex() == KEY_HEX


def test_roundtrip():
    lap, ph = pair()
    f = lap.seal("Thello")
    assert int.from_bytes(f[:4], "big") == len(f) - 4
    assert ph.open(body(f)) == "Thello"
    assert lap.open(body(ph.seal("OK"))) == "OK"


def test_replay_rejected():
    lap, ph = pair()
    f = lap.seal("Ta")
    ph.open(body(f))
    with pytest.raises(ValueError):
        ph.open(body(f))


def test_wrong_secret():
    lap = Session(SECRET, PN, LN, True)
    ph = Session("QRSTUVWXYZ234567", PN, LN, False)
    with pytest.raises(ValueError):
        ph.open(body(lap.seal("Ta")))


def test_direction_separated():
    lap, _ = pair()
    other = Session(SECRET, PN, LN, True)
    with pytest.raises(ValueError):
        other.open(body(lap.seal("Ta")))


def test_secret_helpers():
    s = new_secret()
    assert len(s) == 16 and len(parse_secret(s)) == 10
