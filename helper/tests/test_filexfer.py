import os, sys
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import filexfer
from filexfer import Incoming, messages, safe_name

BS = chr(92)


def test_safe_name_strips_traversal_and_reserved():
    assert safe_name(BS.join(["..", "..", "x.txt"])) == "x.txt"
    assert safe_name("../../etc/passwd") == "passwd"
    assert safe_name("C:" + BS + "a" + BS + "b.png") == "b.png"
    assert safe_name("C:b.png") == "b.png"
    assert safe_name("CON.txt") == "_CON.txt"
    assert safe_name("nul") == "_nul"
    assert safe_name("") == "file" and safe_name("...") == "file"
    assert safe_name("a<b>c?.txt") == "abc.txt"
    assert safe_name("name. ") == "name"


def test_messages_roundtrip_through_incoming(tmp_path):
    src = tmp_path / "pic.bin"
    data = os.urandom(100 * 1024 + 7)
    src.write_bytes(data)
    inc = Incoming(str(tmp_path / "in"))
    saved = None
    for m in messages(str(src)):
        saved = inc.feed(m) or saved
    assert open(saved, "rb").read() == data and os.path.basename(saved) == "pic.bin"
    assert all(len(m) < 60000 for m in messages(str(src)))


def test_incoming_never_overwrites(tmp_path):
    src = tmp_path / "a.txt"
    src.write_text("one")
    inc = Incoming(str(tmp_path / "in"))
    paths = []
    for _ in range(2):
        for m in messages(str(src)):
            p = inc.feed(m)
            if p:
                paths.append(os.path.basename(p))
    assert paths == ["a.txt", "a (1).txt"]


def test_abort_deletes_partial(tmp_path):
    src = tmp_path / "big.bin"
    src.write_bytes(os.urandom(100 * 1024))
    inc = Incoming(str(tmp_path / "in"))
    ms = list(messages(str(src)))
    for m in ms[:3]:
        inc.feed(m)
    inc.abort()
    assert os.listdir(tmp_path / "in") == []
    for m in ms:                       # a fresh transfer still works afterwards
        saved = inc.feed(m)
    assert os.path.getsize(saved) == 100 * 1024


def test_incoming_rejects_wrong_size_and_stray_chunks(tmp_path):
    inc = Incoming(str(tmp_path / "in"))
    assert inc.feed("FCAAAA") is None and inc.feed("FE") is None      # chunks with no start
    inc.feed("FBx.bin|10"); inc.feed("FCAAAA"); assert inc.feed("FE") is None   # 3 bytes, not 10
    assert os.listdir(tmp_path / "in") == []


def test_oversize_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(filexfer, "MAX_BYTES", 10)
    src = tmp_path / "x.bin"
    src.write_bytes(b"0123456789ABC")
    with pytest.raises(ValueError):
        list(messages(str(src)))
    inc = Incoming(str(tmp_path / "in"))
    assert inc.feed("FBbig.bin|11") is None and inc.feed("FE") is None
    assert not os.path.exists(tmp_path / "in") or os.listdir(tmp_path / "in") == []


def test_parse_photos_skips_bad_lines():
    text = "12\tIMG_1.jpg\t1500000\t2026-12-08 14:03\n\nbroken line\n\t\t\t\n13\tScreenshot.png\tabc\t2026-12-08 14:04\n14\tb.png\t2048\t2026-12-07 09:00"
    items = filexfer.parse_photos(text)
    assert [i[1] for i in items] == ["12", "14"]


def test_parse_photos_label_has_name_and_size():
    label, pid, search = filexfer.parse_photos("12\tIMG_1.jpg\t1500000\t2026-12-08 14:03")[0]
    assert "IMG_1.jpg" in label and "1.4 MB" in label and "2026-12-08 14:03" in label
    assert pid == "12" and "img_1.jpg" in search.lower()
    assert "2.0 KB" in filexfer.parse_photos("1\ta.png\t2048\td")[0][0]
