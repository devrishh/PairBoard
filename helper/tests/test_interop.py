import os, socket, subprocess, sys, time
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from proto import Session

JDK = r"C:\Users\Rishi dev\.jdks\openjdk-25.0.1\bin\java.exe"
CP = r"C:\Pairboard\build\desktop"
SECRET = "ABCDEFGHIJKLMNOP"
KEY_HEX = "e172dd0c9238897a6a0a7fcad0722716ac4e02eabe7f51b3748f681e83ece781"
_port = [47810]


def read_n(s, n):
    b = b""
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c:
            raise EOFError
        b += c
    return b


@pytest.fixture()
def server():
    _port[0] += 1
    p = subprocess.Popen([JDK, "-cp", CP, "InteropServer", str(_port[0]), SECRET],
                         stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "READY"
    yield p, _port[0]
    p.kill()


def connect(port, secret=SECRET):
    s = socket.create_connection(("127.0.0.1", port), timeout=3)
    pn = read_n(s, 16)
    ln = os.urandom(16)
    s.sendall(ln)
    return s, Session(secret, pn, ln, True)


def test_python_client_to_java_server(server):
    p, port = server
    s, se = connect(port)
    s.sendall(se.seal("H"))
    n = int.from_bytes(read_n(s, 4), "big")
    assert se.open(read_n(s, n)) == "OK"
    s.sendall(se.seal("Thi")); s.sendall(se.seal("KENTER"))
    assert p.stdout.readline().strip() == "MSG H"
    assert p.stdout.readline().strip() == "MSG Thi"
    assert p.stdout.readline().strip() == "MSG KENTER"


def test_wrong_secret_gets_no_ok(server):
    p, port = server
    s, se = connect(port, "QRSTUVWXYZ234567")
    s.sendall(se.seal("H"))
    s.settimeout(3)
    t = time.time()
    with pytest.raises((EOFError, ConnectionError, socket.timeout)):
        read_n(s, 4)
    assert time.time() - t <= 3.5


def test_java_key_matches_vector():
    out = subprocess.check_output([JDK, "-cp", CP, "InteropServer", "--print-key", SECRET], text=True)
    assert out.strip() == KEY_HEX
