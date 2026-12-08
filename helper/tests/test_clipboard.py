import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from clipboard import ClipboardSync, MAX


def make():
    sent, box = [], {"text": None, "seq": 0}

    def write(t):
        box["text"] = t
        box["seq"] += 1
    cs = ClipboardSync(sent.append, lambda: box["text"], write, lambda: box["seq"])
    return cs, sent, box


def copy(box, text):
    box["text"] = text
    box["seq"] += 1


def test_poll_sends_changed_text_once():
    cs, sent, box = make()
    copy(box, "hello")
    cs.poll(); cs.poll()
    assert sent == ["Yhello"]


def test_poll_ignores_echo_of_remote_text():
    cs, sent, box = make()
    cs.on_remote("x")
    cs.poll()
    assert box["text"] == "x" and sent == []
    copy(box, "x")                   # the same text copied again locally is still the echo
    cs.poll()
    assert sent == []


def test_poll_skips_non_text_empty_and_oversized():
    cs, sent, box = make()
    for bad in (None, "", "a" * (MAX + 1)):
        copy(box, bad)
        cs.poll()
    assert sent == []
    copy(box, "ok"); cs.poll()
    assert sent == ["Yok"]


def test_push_now_sends_current_text_and_not_twice():
    cs, sent, box = make()
    copy(box, "current")
    cs.push_now(); cs.poll()
    assert sent == ["Ycurrent"]


def test_resync_marks_current_clipboard_as_seen():
    cs, sent, box = make()
    copy(box, "secret copied outside phone mode")
    cs.resync(); cs.poll()
    assert sent == []


def test_on_remote_rejects_empty_and_oversized():
    cs, sent, box = make()
    cs.on_remote(""); cs.on_remote("b" * (MAX + 1))
    assert box["text"] is None


def test_real_clipboard_roundtrip_and_sequence():
    import pytest, winkeys
    before = winkeys.clipboard_read()
    if before is None and winkeys.user32.CountClipboardFormats() > 0:
        pytest.skip("clipboard holds a non-text item; not overwriting it")
    n = winkeys.clipboard_seq()
    try:
        winkeys.clipboard_write("pairboard test é中\U0001F600")
        assert winkeys.clipboard_read() == "pairboard test é中\U0001F600"
        assert winkeys.clipboard_seq() != n
    finally:
        if before:
            winkeys.clipboard_write(before)
