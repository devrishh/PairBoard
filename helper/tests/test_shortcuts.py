import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import shortcuts


def test_shortcuts_defaults_created_and_invalid_json_falls_back(tmp_path):
    p = tmp_path / "s.json"
    d = shortcuts.load(str(p))
    assert p.exists()
    assert d["apps"] == {"1": "Instagram", "2": "WhatsApp", "3": "Google"} and len(d["snippets"]) >= 2
    p.write_text("{bad", encoding="utf-8")
    assert shortcuts.load(str(p)) == d


def test_shortcuts_custom_values_loaded(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"apps": {"4": "Telegram", "1": "Reddit"}, "snippets": ["hi"]}), encoding="utf-8")
    d = shortcuts.load(str(p))
    assert d["apps"] == {"1": "Reddit", "2": "WhatsApp", "3": "Google", "4": "Telegram"}
    assert d["snippets"] == ["hi"]


def test_shortcuts_wrong_types_fall_back(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"apps": ["x"], "snippets": "no", "extra": 1}), encoding="utf-8")
    d = shortcuts.load(str(p))
    assert d["apps"]["1"] == "Instagram" and isinstance(d["snippets"], list)
