"""User-editable shortcuts: shortcuts.json in the Pairboard config folder (apps for Alt+1..9, text snippets for Alt+Shift+T)."""
import json
import os

DEFAULTS = {"apps": {"1": "Instagram", "2": "WhatsApp", "3": "Google"},
            "snippets": ["On my way", "Thanks, I'll get back to you shortly."]}


def path() -> str:
    return os.environ.get("PAIRBOARD_SHORTCUTS") or os.path.join(os.environ.get("APPDATA", "."), "Pairboard", "shortcuts.json")


def load(p: str = None) -> dict:
    """Defaults, overridden by the file. A missing file is created; an unreadable one falls back with one printed line."""
    p = p or path()
    d = {"apps": dict(DEFAULTS["apps"]), "snippets": list(DEFAULTS["snippets"])}
    if not os.path.exists(p):
        try:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                json.dump(DEFAULTS, f, indent=2)
        except OSError:
            pass
        return d
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
        apps, snips = data.get("apps", {}), data.get("snippets", [])
        if isinstance(apps, dict):
            d["apps"].update({str(k): str(v) for k, v in apps.items() if str(k) in "123456789" and str(v).strip()})
        if isinstance(snips, list) and all(isinstance(x, str) for x in snips):
            d["snippets"] = snips
    except (OSError, ValueError, AttributeError):
        print("shortcuts.json could not be read - using the defaults")
    return d
