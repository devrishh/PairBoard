"""Drives the real APK on the emulator through adb-forwarded 127.0.0.1:47800. Usage: e2e_controls.py SECRET"""
import os, subprocess, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from link import Link
from picker import parse_apps

ADB = os.path.expandvars(r"%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe")


def adb(*a):
    return subprocess.run([ADB, "-s", "emulator-5554", *a], capture_output=True, text=True).stdout


def top():
    out = adb("shell", "dumpsys", "activity", "activities")
    return next((l.strip() for l in out.splitlines() if "topResumedActivity" in l), "?")


def overlay():
    return "com.pairboard" in adb("shell", "dumpsys", "window", "windows") and "TYPE_ACCESSIBILITY_OVERLAY" in adb("shell", "dumpsys", "window", "windows")


got = []
lk = Link("127.0.0.1", 47800, sys.argv[1], lambda: print("LOST"), on_message=got.append)
lk.connect(timeout=10)
ok = True


def check(name, cond, extra=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name, extra)


lk.send("L"); time.sleep(4)
apps = parse_apps(got[-1][1:]) if got else []
print("apps:", len(apps), [a for a in apps][:6])
check("app list has Settings", any(p == "com.android.settings" for _, p in apps))
check("app list hides Pairboard", all(p != "com.pairboard" for _, p in apps))

lk.send("Acom.android.settings"); time.sleep(5)
check("A opens Settings", "settings" in top().lower(), top())
lk.send("GHOME"); time.sleep(4)
check("GHOME goes to launcher", "settings" not in top().lower(), top())
lk.send("Acom.android.settings"); time.sleep(4)
lk.send("GRECENTS"); time.sleep(4)
check("GRECENTS opens recents", "recents" in top().lower() or "quickstep" in top().lower() or "launcher" in top().lower(), top())
lk.send("GHOME"); time.sleep(3)
lk.send("GPTR_SHOW"); time.sleep(2)
check("pointer overlay shown", overlay())
for _ in range(5):
    lk.send("P12,0")
lk.send("GTAP"); time.sleep(2)
lk.send("GSWIPE_UP"); time.sleep(2)
lk.send("GPTR_HIDE"); time.sleep(2)
check("pointer overlay hidden", not overlay())
adb("exec-out", "screencap", "-p")
print("ALL PASS" if ok else "SOME FAILED")
lk.close()
