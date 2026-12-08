import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from router import Router

CTRL, ALT, SHIFT, F12, A, V, BS, CAPS = 0xA2, 0xA4, 0xA0, 0x7B, 0x41, 0x56, 0x08, 0x14


def make(uni=None, picker=None, search=None, app=None, snippets=None, send_file=None, photos=None):
    sent = []
    seen = []

    def to_unicode(vk, scan, mods):
        seen.append((vk, mods))
        return uni if uni is not None else ("A" if "shift" in mods or "caps" in mods else "a") if vk == A else ""
    r = Router(sent.append, to_unicode, on_picker=picker, on_search=search, on_app=app, on_snippets=snippets, on_send_file=send_file, on_photos=photos)
    r.seen = seen
    return r, sent


def to_phone(r):
    for vk in (CTRL, ALT):
        assert r.handle(vk, 0, True) is False
    assert r.handle(F12, 0, True) is True
    assert r.handle(F12, 0, False) is True
    assert r.phone_mode


def test_toggle_blocks_f12_and_flips_mode():
    r, _ = make()
    to_phone(r)
    r.handle(CTRL, 0, False); r.handle(ALT, 0, False)
    for vk in (CTRL, ALT):
        r.handle(vk, 0, True)
    assert r.handle(F12, 0, True) is True
    assert not r.phone_mode


def test_modifier_up_passes_after_toggle():
    r, _ = make()
    to_phone(r)
    assert r.handle(CTRL, 0, False) is False
    assert r.handle(ALT, 0, False) is False


def test_phone_mode_blocks_and_sends_text():
    r, sent = make()
    r.set_phone_mode(True)
    assert r.handle(A, 0, True) is True
    assert r.handle(A, 0, False) is True
    assert sent == ["Ta"]


def test_laptop_mode_passes_everything():
    r, sent = make()
    assert r.handle(A, 0, True) is False and r.handle(A, 0, False) is False
    assert sent == []


def test_blocked_key_up_stays_blocked_after_switch_back():
    r, _ = make()
    r.set_phone_mode(True)
    r.handle(A, 0, True)
    r.set_phone_mode(False)
    assert r.handle(A, 0, False) is True
    assert r.handle(A, 0, True) is False


def test_local_key_held_into_phone_mode_up_passes():
    r, sent = make()
    r.handle(A, 0, True)
    r.set_phone_mode(True)
    assert r.handle(A, 0, True) is False  # autorepeat of a locally-delivered key
    assert r.handle(A, 0, False) is False
    assert sent == []


def test_named_keys():
    r, sent = make()
    r.set_phone_mode(True)
    r.handle(BS, 0, True)
    r.handle(0x0D, 0, True)
    assert sent == ["KBACKSPACE", "KENTER"]


def test_ctrl_combo():
    r, sent = make()
    r.set_phone_mode(True)
    r.handle(CTRL, 0, True)
    assert r.handle(V, 0, True) is True
    assert sent == ["CV"]


def test_alt_combo_swallowed_not_sent():
    r, sent = make()
    r.set_phone_mode(True)
    r.handle(ALT, 0, True)
    assert r.handle(0x5A, 0, True) is True      # Alt+Z: unmapped, swallowed
    assert sent == []


def test_autorepeat_repeats_text():
    r, sent = make()
    r.set_phone_mode(True)
    r.handle(A, 0, True); r.handle(A, 0, True)
    assert sent == ["Ta", "Ta"]


def test_shift_and_caps_reach_to_unicode():
    r, sent = make()
    r.set_phone_mode(True)
    r.handle(SHIFT, 0, True)
    r.handle(A, 0, True)
    r.handle(SHIFT, 0, False)
    r.handle(CAPS, 0, True); r.handle(CAPS, 0, False)
    r.handle(A, 0, True)
    assert sent == ["TA", "TA"]


def test_altgr_not_ctrl_combo():
    r, sent = make(uni="@")
    r.set_phone_mode(True)
    r.handle(0xA2, 0, True); r.handle(0xA5, 0, True)  # fake LCtrl + RAlt = AltGr
    r.handle(0x51, 0, True)
    assert sent == ["T@"]
    assert "altgr" in r.seen[-1][1]


def test_connection_lost_returns_to_laptop():
    r, sent = make()
    r.set_phone_mode(True)
    r.handle(A, 0, True)
    r.connection_lost()
    assert not r.phone_mode
    assert r.handle(0x42, 0, True) is False
    assert r.handle(A, 0, False) is True


def test_non_bmp_passthrough():
    r, sent = make(uni="\U0001F600")
    r.set_phone_mode(True)
    r.handle(0x42, 0, True)
    assert sent == ["T\U0001F600"]


def test_cannot_enable_without_link():
    sent = []
    r = Router(sent.append, lambda *a: "", can_enable=lambda: False)
    for vk in (CTRL, ALT):
        r.handle(vk, 0, True)
    assert r.handle(F12, 0, True) is True
    assert not r.phone_mode


def phone(**kw):
    r, sent = make(**kw)
    r.set_phone_mode(True)
    return r, sent


def hold(r, *vks):
    for v in vks:
        r.handle(v, 0, True)


def test_esc_is_back():
    r, sent = phone()
    r.handle(0x1B, 0, True)
    assert sent == ["GBACK"]


def test_alt_f4_home_alt_tab_recents():
    r, sent = phone()
    hold(r, ALT); r.handle(0x73, 0, True)
    r.handle(0x09, 0, True)
    assert sent == ["GHOME", "GRECENTS"]


def test_pgdn_pgup_swipes():
    r, sent = phone()
    r.handle(0x22, 0, True); r.handle(0x21, 0, True)
    assert sent == ["GSWIPE_UP", "GSWIPE_DOWN"]


def test_alt_space_opens_phone_search_sends_nothing():
    calls = []
    r, sent = phone(search=lambda: calls.append(1))
    hold(r, ALT); r.handle(0x20, 0, True)
    assert calls == [1] and sent == []


def test_alt_shift_space_opens_app_picker():
    picks, searches = [], []
    r, sent = phone(picker=lambda: picks.append(1), search=lambda: searches.append(1))
    hold(r, ALT, 0xA0); r.handle(0x20, 0, True)
    assert picks == [1] and searches == [] and sent == []


def test_pointer_toggle_only_in_phone_mode():
    r, sent = make()
    hold(r, CTRL, ALT)
    assert r.handle(0x7A, 0, True) is False and not r.pointer_mode
    r2, sent2 = phone()
    hold(r2, CTRL, ALT)
    assert r2.handle(0x7A, 0, True) is True and r2.pointer_mode
    assert sent2 == []
    r2.handle(0x7A, 0, False); r2.handle(0x7A, 0, True)
    assert not r2.pointer_mode and sent2 == []


def test_pointer_arrows_and_clicks():
    r, sent = phone()
    r._set_pointer(True); sent.clear()
    r.handle(0x27, 0, True)
    hold(r, SHIFT); r.handle(0x25, 0, True); r.handle(SHIFT, 0, False)
    r.handle(0x0D, 0, True)
    hold(r, SHIFT); r.handle(0x0D, 0, True); r.handle(SHIFT, 0, False)
    hold(r, CTRL); r.handle(0x0D, 0, True); r.handle(CTRL, 0, False)
    r.handle(BS, 0, True)
    r.handle(A, 0, True)
    assert sent == ["P12,0", "P-48,0", "GTAP", "GLONG", "GDOUBLE", "GBACK"]


def test_leaving_phone_mode_ends_pointer_mode():
    r, sent = phone()
    r._set_pointer(True)
    r.set_phone_mode(False)
    assert not r.pointer_mode and sent == []


def test_connection_lost_clears_pointer_mode_without_sending():
    r, sent = phone()
    r._set_pointer(True); sent.clear()
    r.connection_lost()
    assert not r.pointer_mode and sent == []


def test_picker_open_passes_keys_locally():
    r, sent = phone()
    r.handle(A, 0, True)             # blocked before the picker opened
    r.picker_open = True
    assert r.handle(0x42, 0, True) is False
    assert r.handle(0x42, 0, False) is False
    assert r.handle(A, 0, False) is True   # earlier blocked key's up stays blocked
    assert sent == ["Ta"]


def test_shift_enter_is_newline_enter_is_enter():
    r, sent = phone()
    r.handle(0x0D, 0, True)
    hold(r, SHIFT); r.handle(0x0D, 0, True)
    assert sent == ["KENTER", "KNEWLINE"]


def test_t_in_pointer_mode_returns_to_typing_and_stays_on_phone():
    r, sent = phone()
    r._set_pointer(True); sent.clear()
    assert r.handle(0x54, 0, True) is True
    assert not r.pointer_mode and r.phone_mode and sent == []
    r.handle(0x54, 0, False)
    r.handle(A, 0, True)
    assert sent == ["Ta"]


def test_t_types_normally_outside_pointer_mode():
    r, sent = phone(uni="t")
    r.handle(0x54, 0, True)
    assert sent == ["Tt"]


def test_alt_e_opens_emoji_picker():
    calls = []
    sent = []
    r = Router(sent.append, lambda *a: "", on_emoji=lambda: calls.append(1))
    r.set_phone_mode(True)
    r.handle(ALT, 0, True); r.handle(0x45, 0, True)
    assert calls == [1] and sent == []


def test_alt_digits_call_on_app_with_number():
    opened = []
    r, sent = phone(app=opened.append)
    hold(r, ALT)
    for vk in (0x31, 0x32, 0x39):
        r.handle(vk, 0, True); r.handle(vk, 0, False)
    assert opened == [1, 2, 9] and sent == []


def test_alt_left_right_swipe():
    r, sent = phone()
    hold(r, ALT)
    r.handle(0x25, 0, True); r.handle(0x25, 0, False)
    r.handle(0x27, 0, True); r.handle(0x27, 0, False)
    assert sent == ["GSWIPE_RIGHT", "GSWIPE_LEFT"]


def test_alt_t_turns_typing_on_and_alt_shift_t_opens_snippets():
    calls = []
    r, sent = phone(snippets=lambda: calls.append(1))
    hold(r, ALT); r.handle(0x54, 0, True); r.handle(0x54, 0, False)
    assert sent == ["GFOCUS"] and calls == []              # puts the cursor in the phone's text box
    hold(r, 0xA0)                                           # Shift
    r.handle(0x54, 0, True)
    assert calls == [1] and sent == ["GFOCUS"]


def test_alt_shortcut_does_not_repeat_when_held():
    calls, opened = [], []
    r, sent = phone(search=lambda: calls.append(1), app=opened.append)
    hold(r, ALT)
    for _ in range(5):
        r.handle(0x20, 0, True)         # autorepeat
    r.handle(0x31, 0, True); r.handle(0x31, 0, True)
    assert calls == [1] and opened == [1] and sent == []


def test_pointer_space_and_enter_both_click():
    r, sent = phone()
    hold(r, CTRL, ALT); r.handle(0x7A, 0, True); r.handle(0x7A, 0, False)
    r.handle(CTRL, 0, False); r.handle(ALT, 0, False)
    sent.clear()
    for vk in (0x0D, 0x20):
        r.handle(vk, 0, True); r.handle(vk, 0, False)
    assert sent == ["GTAP", "GTAP"]


def test_mousepad_moves_clicks_wheel():
    import mouse
    sent, t = [], [0.0]
    pad = mouse.MousePad(sent.append, lambda: t[0])
    assert pad.handle("move", 5, 5) is False and pad.take() is None   # not engaged: untouched
    pad.engage(100, 100)
    pad.handle("move", 110, 95); pad.handle("move", 103, 100)
    t[0] = 0.01
    m = pad.take()
    assert m.startswith("P") and pad.take() is None
    # left click flushes pending movement first, then taps; slow hold = long press
    pad.handle("move", 110, 100); t[0] = 0.02
    pad.handle("down", 0, 0, "left"); pad.handle("up", 0, 0, "left")
    assert sent[0].startswith("P") and sent[1] == "GTAP"
    sent.clear()
    pad.handle("down", 0, 0, "left"); t[0] = 1.0; pad.handle("up", 0, 0, "left")
    assert sent == ["GLONG"]
    sent.clear()
    pad.handle("down", 0, 0, "right")                      # right = hold, sent on press
    assert sent == ["GLONG"] and pad.hand() == "fist"
    pad.handle("up", 0, 0, "right")
    pad.handle("down", 0, 0, "middle"); pad.handle("up", 0, 0, "middle")
    assert sent == ["GLONG", "GHOME"] and pad.hand() == "open"
    sent.clear()
    t[0] = 5.0
    pad.handle("wheel", 0, 0, 120); pad.handle("wheel", 0, 0, 120)    # second notch is inside the gap: held back, not lost
    assert sent == ["GSCROLL1"]
    t[0] = 5.5; pad.flush_scroll()
    t[0] = 7.0; pad.handle("wheel", 0, 0, -120)
    assert sent == ["GSCROLL1", "GSCROLL1", "GSCROLL-1"]
    assert pad.handle("up", 0, 0, "left") is False     # release of a press the laptop saw


def test_mousepad_gain_and_subpixel_remainder():
    import mouse
    assert 0.1 < mouse.gain(0) <= 0.35                       # slow hand: fine control, a small movement stays small
    assert mouse.gain(0) < mouse.gain(800) < mouse.gain(3000) <= 1.0   # faster hand covers more, never more than 1 dp per laptop pixel
    t = [0.0]
    pad = mouse.MousePad(lambda m: None, lambda: t[0])
    pad.engage(0, 0)
    total = 0
    for i in range(1, 101):                       # 100 one-pixel nudges at a slow, steady pace
        pad.handle("move", 1, 0); t[0] = i * 0.01
        m = pad.take()
        total += int(m[1:].split(",")[0]) if m else 0
    assert abs(total - 100 * mouse.gain(100)) <= 1.0                  # nothing lost to rounding


def test_shift_tab_toggles_phone_mode_and_is_blocked():
    r, sent = make()
    hold(r, SHIFT)
    assert r.handle(0x09, 0, True) is True and r.phone_mode
    assert r.handle(0x09, 0, True) is True and r.phone_mode        # autorepeat: still one toggle
    r.handle(0x09, 0, False)
    assert r.handle(0x09, 0, True) is True and not r.phone_mode
    assert sent == []


def test_shift_tab_passes_through_when_not_connected_or_with_other_modifiers():
    r = Router(lambda m: None, lambda *a: "", is_connected=lambda: False)
    hold(r, SHIFT)
    assert r.handle(0x09, 0, True) is False and not r.phone_mode    # no phone: normal Shift+Tab
    r.handle(0x09, 0, False)
    r2, _ = make()
    hold(r2, SHIFT, ALT)
    assert r2.handle(0x09, 0, True) is False and not r2.phone_mode  # Alt+Shift+Tab untouched


def test_alt_phone_buttons_send_messages():
    r, sent = phone()
    hold(r, ALT)
    for vk in (0x26, 0x28, 0x4E, 0x51, 0x53, 0x4C, 0x50, 0x41, 0x44):
        r.handle(vk, 0, True); r.handle(vk, 0, False)
    assert sent == ["GVOLUP", "GVOLDOWN", "GNOTIF", "GQS", "GSHOT", "GLOCK", "GPOWER", "GANSWER", "GDECLINE"]


def test_phone_button_keys_ignored_outside_phone_mode():
    r, sent = make()
    hold(r, ALT)
    assert r.handle(0x4E, 0, True) is False and sent == []


def test_alt_f_sends_file_and_alt_g_gets_photos():
    sends, gets = [], []
    r, sent = phone(send_file=lambda: sends.append(1), photos=lambda: gets.append(1))
    hold(r, ALT)
    r.handle(0x46, 0, True); r.handle(0x46, 0, False)
    r.handle(0x47, 0, True); r.handle(0x47, 0, False)
    assert sends == [1] and gets == [1] and sent == []


def test_wheel_scroll_is_proportional_and_small_touchpad_steps_add_up():
    import mouse
    sent, t = [], [0.0]
    pad = mouse.MousePad(sent.append, lambda: t[0])
    pad.engage(0, 0)
    for i in range(4):                                  # a touchpad sends many small steps for one swipe
        t[0] = i * 0.01; pad.handle("wheel", 0, 0, 30)
    t[0] = 0.3; pad.flush_scroll()
    assert sent == ["GSCROLL1"]                           # 4 x 30 = one notch, not four scrolls
    sent.clear()
    t[0] = 1.0; pad.handle("wheel", 0, 0, -1200)         # a hard spin is capped
    assert sent == ["GSCROLL-4"]
    sent.clear()
    t[0] = 2.0; pad.handle("wheel", 0, 0, 10); t[0] = 2.5; pad.flush_scroll()
    assert sent == []                                    # a nudge too small to count scrolls nothing
