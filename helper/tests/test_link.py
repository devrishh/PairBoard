import os, socket, subprocess, sys, threading, time
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from link import Link, AuthError
from test_interop import JDK, CP, SECRET

_port = [47830]


@pytest.fixture()
def server():
    _port[0] += 1
    p = subprocess.Popen([JDK, "-cp", CP, "InteropServer", str(_port[0]), SECRET], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "READY"
    yield p, _port[0]
    p.kill()


def test_connect_ok(server):
    p, port = server
    lk = Link("127.0.0.1", port, SECRET, lambda: None)
    lk.connect()
    lk.send("Thi")
    lines = [p.stdout.readline().strip() for _ in range(2)]
    assert lines == ["MSG H", "MSG Thi"]
    lk.close()


def test_wrong_secret_raises_autherror_within_4s(server):
    _, port = server
    t = time.time()
    with pytest.raises(AuthError):
        Link("127.0.0.1", port, "QRSTUVWXYZ234567", lambda: None).connect()
    assert time.time() - t < 4


def test_server_closed_calls_on_lost(server):
    p, port = server
    lost = threading.Event()
    lk = Link("127.0.0.1", port, SECRET, lost.set)
    lk.connect()
    p.kill()
    assert lost.wait(20)


def test_send_does_not_block_when_peer_stalls():
    srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1)
    port = srv.getsockname()[1]
    box = {}

    def fake_phone():
        c, _ = srv.accept()
        pn = os.urandom(16); c.sendall(pn)
        ln = c.recv(16, socket.MSG_WAITALL)
        from proto import Session
        se = Session(SECRET, pn, ln, False)
        n = int.from_bytes(c.recv(4, socket.MSG_WAITALL), "big"); se.open(c.recv(n, socket.MSG_WAITALL))
        c.sendall(se.seal("OK")); box["c"] = c  # then never read again

    threading.Thread(target=fake_phone, daemon=True).start()
    lk = Link("127.0.0.1", port, SECRET, lambda: None)
    lk.connect()
    t = time.time()
    for _ in range(20000):
        lk.send("Tx" * 50)
    assert time.time() - t < 0.5
    lk.close()


def test_on_message_receives_non_ok_frames(server):
    _, port = server
    got = []
    ev = threading.Event()
    lk = Link("127.0.0.1", port, SECRET, lambda: None, on_message=lambda m: (got.append(m), ev.set()))
    lk.connect()
    lk.send("L")
    assert ev.wait(3)
    assert got == ["Lbeta\tcom.beta\nAlpha\tcom.alpha"]
    lk.close()
