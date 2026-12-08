"""Real helper -> adb-forwarded emulator running the real APK. Usage: e2e_android.py SECRET"""
import ctypes, json, os, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
u = ctypes.windll.user32
def key(vk, up=False):
    u.keybd_event(vk, 0, 2 if up else 0, 0); time.sleep(0.05)
def tap(vk): key(vk); key(vk, True)
cfg = os.path.join(tempfile.mkdtemp(), "c.json")
json.dump({"ip": "127.0.0.1", "port": 47800, "secret": sys.argv[1]}, open(cfg, "w"))
env = dict(os.environ, PAIRBOARD_CONFIG=cfg, PAIRBOARD_ACCEPT_INJECTED="1")
h = subprocess.Popen([sys.executable, os.path.join(HERE, "..", "main.py")], env=env, stdout=subprocess.DEVNULL)
try:
    time.sleep(8)  # connect (emulator is slow)
    key(0xA2); key(0xA4); tap(0x7B); key(0xA4, True); key(0xA2, True)
    time.sleep(1)
    for c in "hello": tap(ord(c.upper()))
    key(0xA0); tap(ord("W")); key(0xA0, True)
    for c in "orld": tap(ord(c.upper()))
    tap(0x08)
    time.sleep(3)
    key(0xA2); key(0xA4); tap(0x7B); key(0xA4, True); key(0xA2, True)
finally:
    h.kill()
