"""End-to-end: real hook + real link against the Java stand-in phone. Run: python tests/e2e_hook.py"""
import ctypes, json, os, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_interop import JDK, CP, SECRET

PORT = 47850
u = ctypes.windll.user32


def key(vk, up=False):
    u.keybd_event(vk, 0, 2 if up else 0, 0)
    time.sleep(0.03)


def tap(vk):
    key(vk); key(vk, True)


srv = subprocess.Popen([JDK, "-cp", CP, "InteropServer", str(PORT), SECRET], stdout=subprocess.PIPE, text=True)
assert srv.stdout.readline().strip() == "READY"
cfg = os.path.join(tempfile.mkdtemp(), "c.json")
json.dump({"ip": "127.0.0.1", "port": PORT, "secret": SECRET}, open(cfg, "w"))
env = dict(os.environ, PAIRBOARD_CONFIG=cfg, PAIRBOARD_ACCEPT_INJECTED="1")
helper = subprocess.Popen([os.environ["PAIRBOARD_EXE"]] if os.environ.get("PAIRBOARD_EXE") else [sys.executable, os.path.join(HERE, "..", "main.py")], env=env,
                          stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
try:
    assert srv.stdout.readline().strip() == "MSG H", "helper never connected"
    time.sleep(0.5)
    key(0xA2); key(0xA4); tap(0x7B); key(0xA4, True); key(0xA2, True)   # toggle on
    for vk in (0x41, 0x42, 0x43):
        tap(vk)
    key(0xA0); tap(0x41); key(0xA0, True)                                 # shift+a
    tap(0x08)
    tap(0x1B)                                                             # Esc
    key(0xA4); tap(0x73); key(0xA4, True)                                 # Alt+F4
    tap(0x22)                                                             # PgDn
    key(0xA2); key(0xA4); tap(0x7A); key(0xA4, True); key(0xA2, True)   # Ctrl+Alt+F11: pointer on
    time.sleep(0.3)
    tap(0x54)                                                             # T: back to typing
    time.sleep(0.3)
    key(0xA0); tap(0x09); key(0xA0, True)                               # Shift+Tab: toggle off
    time.sleep(0.5)
    srv.kill()
    out = [l.strip() for l in srv.stdout.read().splitlines()]
    got = [l[4:] for l in out if l.startswith("MSG ") and l != "MSG P" and not l.startswith("MSG Y")]   # Y = clipboard push, depends on the laptop clipboard
    print("server saw:", got)
    assert got == ["GPTR_HIDE", "Mlaptop", "GPTR_SHOW", "Mphone", "Ta", "Tb", "Tc", "TA", "KBACKSPACE", "GBACK", "GHOME", "GSWIPE_UP", "Mpointer", "Mphone", "GPTR_HIDE", "Mlaptop"], got
    print("E2E PASS")
finally:
    u.SystemParametersInfoW(0x57, 0, None, 0)    # never leave the cursor hidden after a failed run
    subprocess.run(['taskkill', '/F', '/T', '/PID', str(helper.pid)], capture_output=True); srv.kill()
    err = helper.stderr.read().decode(errors="replace")
    if err.strip():
        print("helper stderr:", err[-1500:])
