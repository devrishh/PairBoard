import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from picker import parse_apps, rank


def test_parse_apps_sorted_and_clean():
    text = "zeta\tcom.z\n\nAlpha\tcom.a\nbroken line\n\tcom.nolabel\nBeta\t\nbeta2\tcom.b2"
    assert parse_apps(text) == [("Alpha", "com.a"), ("beta2", "com.b2"), ("zeta", "com.z")]


def test_emoji_items_searchable():
    import emoji
    items = emoji.items()
    assert len(items) > 3500                          # the full current Unicode set, not a hand-picked list
    hit = [v for _, v, search in items if "joy" in search]
    assert "😂" in hit
    assert all(len(v) >= 1 and isinstance(text, str) for text, v, _ in items)
    assert len({v for _, v, _ in items}) == len(items)   # no duplicates


def test_emoji_covers_flags_families_and_newest():
    import emoji
    values = {v for _, v, _ in emoji.items()}
    assert "🇮🇳" in values                                   # flag: India
    assert "👨‍👩‍👧" in values          # family with ZWJ
    assert "🫨" in values                                              # shaking face (Emoji 15)
    assert "🫩" in values                                              # face with bags under eyes (Emoji 16)
    assert "👍🏽" in values                                   # thumbs up, medium skin tone


def test_emoji_search_by_name_keyword_and_group_with_plain_before_skin_tone():
    import emoji
    from picker import rank
    items = emoji.items()
    def find(q):
        ranked = sorted(((rank(q, s), i) for i, (_, _, s) in enumerate(items) if rank(q, s) is not None))
        return [items[i][1] for _, i in ranked]
    assert "🤣" in find("lol")                                         # keyword, not just the name
    assert "🇮🇳" in find("india")
    assert "🍎" in find("food & drink")                                # group name
    t = find("thumbs up")
    assert t[0] == "👍" and "👍🏽" in t              # plain thumb before skin tones


def test_rank_prefix_word_contains_package():
    wa = "WhatsApp Business" + chr(10) + "com.whatsapp.w4b"
    assert rank("wh", wa) == 0
    assert rank("bus", wa) == 1
    assert rank("tsap", wa) == 2
    assert rank("w4b", wa) == 3
    assert rank("zzz", wa) is None
    assert rank("", wa) == 0


def test_config_merge_blank_keeps_saved():
    import config, pytest
    cur = {"ip": "10.0.0.5", "port": 47800, "secret": "ABCDEFGHIJKLMNOP"}
    assert config.merge(cur, "", "") == cur
    assert config.merge(cur, "10.0.0.9:5000", "")["port"] == 5000
    assert config.merge(cur, "", "qrst uvwx yz23 4567")["secret"] == "QRSTUVWXYZ234567"
    assert config.merge(cur, "10.0.0.9", "")["port"] == 47800
    with pytest.raises(ValueError):
        config.merge(cur, "", "short")
    with pytest.raises(ValueError):
        config.merge(None, "10.0.0.9", "")


def test_config_address_rejects_junk_and_extracts_from_pasted_text():
    import config
    import pytest
    cur = {"ip": "10.0.0.5", "port": 47800, "secret": "ABCDEFGHIJKLMNOP"}
    junk = "Pairboard address " + "x" * 120                      # a pasted sentence is not an address
    with pytest.raises(ValueError):
        config.merge(cur, junk, "")
    with pytest.raises(ValueError):
        config.merge(cur, "10.0.0.9:99999", "")                  # port out of range
    with pytest.raises(ValueError):
        config.merge(cur, "10.0.0.9:abc", "")
    with pytest.raises(ValueError):
        config.merge(cur, "a" * 100, "")                         # one label over 63 characters
    d = config.merge(cur, "Address: 192.168.1.23:47801  Secret: xyz", "")   # the address inside pasted text
    assert (d["ip"], d["port"]) == ("192.168.1.23", 47801)
    assert config.merge(cur, "my-phone.local", "")["ip"] == "my-phone.local"


def test_config_load_drops_an_unusable_saved_address(tmp_path, monkeypatch):
    import json
    import config
    f = tmp_path / "config.json"
    monkeypatch.setenv("PAIRBOARD_CONFIG", str(f))
    f.write_text(json.dumps({"ip": "x" * 112, "port": 47800, "secret": "ABCDEFGHIJKLMNOP"}), encoding="utf-8")
    assert config.load() is None                                   # asks for the address again instead of crashing the connector
    f.write_text(json.dumps({"ip": "10.0.0.5", "port": 47800, "secret": "ABCDEFGHIJKLMNOP"}), encoding="utf-8")
    assert config.load()["ip"] == "10.0.0.5"
