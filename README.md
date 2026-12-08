# PairBoard

Use your Windows laptop's keyboard and mouse on an Android phone over Wi-Fi.

A small Windows helper captures keys and mouse input and sends them to an Android app on the same network. The app injects them through an accessibility service and a custom input method. The link is authenticated with a 16-character secret shown in the phone app.

## Features

- Switch input between laptop and phone with one key
- Type on the phone with the laptop keyboard
- Mouse pointer and swipe gestures on the phone
- Search and launch phone apps, or jump to your favourite apps with hotkeys
- Emoji picker and text snippets
- Send files and photos between laptop and phone
- Clipboard sync

## Layout

| Folder | What it is |
|---|---|
| `helper/` | Windows helper (Python): key and mouse hooks, phone link, emoji picker, file transfer. Tests in `helper/tests`. |
| `android/` | Android app (Java): accessibility service, pointer, typing, server. |
| `artifact/` | Install page (`index.html`). |

## Requirements

- Windows 10/11, Python 3.10+
- Android phone and laptop on the same Wi-Fi
- To build the app: JDK 17+ and the Android SDK

## Setup

1. Build and install the phone app (see below), open it, and enable its accessibility service and input method. It shows an address and a secret.
2. Run the helper from `helper/`:
   ```
   pip install -r requirements.txt
   python main.py
   ```
   Enter the address and secret once; they are saved for next time.

## Build

**Phone app**

Create a signing key once (any key works; keep it private and out of git):
```
keytool -genkeypair -keystore android\debug.keystore -storepass android -keypass android -alias pairboard -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=PairBoard"
```
Create `android\local.properties` with `sdk.dir=<path to your Android SDK>`, then:
```
powershell -File android\build.ps1
```
Output: `dist\pairboard.apk`.

**Helper exe**

From `helper\`:
```
python -m PyInstaller --noconfirm --onefile --name pairboard-helper --distpath ..\dist --workpath ..\build\pyi --specpath ..\build\pyi --add-data "emoji_data.tsv;." main.py
```

**Tests**

From `helper\`:
```
python -m pytest tests -q --ignore=tests/e2e_hook.py
```

## Keys (phone mode)

| Keys | Action |
|---|---|
| Shift+Tab | Switch laptop / phone |
| Alt+T | Typing on |
| Alt+Space | Search apps |
| Alt+1..9 | Your apps |
| Alt+E | Emoji |
| Alt+Shift+T | Snippets |
| Alt+F | Send file |
| Alt+G | Photos |
| Alt+Left / Right | Swipe |
