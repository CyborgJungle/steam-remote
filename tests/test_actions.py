import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import steam_remote as sr  # noqa: E402


class FakeDev:
    def __init__(self):
        self.ev = []

    def emit(self, t, c, v):
        self.ev.append((t, c, v))

    def syn(self):
        self.ev.append("SYN")


def ctl():
    d = FakeDev()
    return d, sr.Controller(d)


def test_move():
    d, c = ctl()
    c.handle({"t": "m", "x": 3, "y": -4})
    assert d.ev == [(sr.EV_REL, sr.REL_X, 3), (sr.EV_REL, sr.REL_Y, -4), "SYN"]


def test_move_clamped():
    d, c = ctl()
    c.handle({"t": "m", "x": 99999, "y": 0})
    assert d.ev == [(sr.EV_REL, sr.REL_X, 2000), "SYN"]


def test_click():
    d, c = ctl()
    c.handle({"t": "c", "b": "r"})
    assert d.ev == [(sr.EV_KEY, sr.BTN_RIGHT, 1), "SYN", (sr.EV_KEY, sr.BTN_RIGHT, 0), "SYN"]


def test_button_hold():
    d, c = ctl()
    c.handle({"t": "b", "b": "l", "d": 1})
    assert d.ev == [(sr.EV_KEY, sr.BTN_LEFT, 1), "SYN"]


def test_scroll_accumulates_to_notch():
    d, c = ctl()
    c.handle({"t": "s", "x": 0, "y": 60})
    assert d.ev == [(sr.EV_REL, sr.REL_WHEEL_HI_RES, 60), "SYN"]
    d.ev.clear()
    c.handle({"t": "s", "x": 0, "y": 60})
    assert d.ev == [(sr.EV_REL, sr.REL_WHEEL_HI_RES, 60), (sr.EV_REL, sr.REL_WHEEL, 1), "SYN"]


def test_scroll_down_and_horizontal():
    d, c = ctl()
    c.handle({"t": "s", "x": 240, "y": -120})
    assert (sr.EV_REL, sr.REL_WHEEL, -1) in d.ev
    assert (sr.EV_REL, sr.REL_HWHEEL, 2) in d.ev
    assert (sr.EV_REL, sr.REL_HWHEEL_HI_RES, 240) in d.ev


def test_named_key():
    d, c = ctl()
    c.handle({"t": "k", "k": "ESC"})
    assert d.ev == [(sr.EV_KEY, 1, 1), "SYN", (sr.EV_KEY, 1, 0), "SYN"]


@pytest.mark.parametrize("name,code", [("F1", 59), ("F10", 68), ("F11", 87), ("F12", 88)])
def test_function_keys(name, code):
    d, c = ctl()
    c.handle({"t": "k", "k": name})
    assert d.ev == [(sr.EV_KEY, code, 1), "SYN", (sr.EV_KEY, code, 0), "SYN"]


def test_text_uppercase_uses_shift():
    d, c = ctl()
    c.handle({"t": "txt", "s": "A"})
    keys = [e for e in d.ev if e != "SYN"]
    assert keys == [(sr.EV_KEY, 42, 1), (sr.EV_KEY, 30, 1), (sr.EV_KEY, 30, 0), (sr.EV_KEY, 42, 0)]


def test_text_symbols():
    d, c = ctl()
    c.handle({"t": "txt", "s": "a1 ?"})
    down = [e[1] for e in d.ev if e != "SYN" and e[2] == 1]
    assert down == [30, 2, 57, 42, 53]


def test_text_ignores_unmappable():
    d, c = ctl()
    c.handle({"t": "txt", "s": "é😀a"})
    down = [e[1] for e in d.ev if e != "SYN" and e[2] == 1]
    assert down == [30]


@pytest.mark.parametrize("msg", [
    {"t": "zzz"},
    {"t": "m", "x": "a", "y": 1},
    {"t": "m", "x": True, "y": 1},
    {"t": "c", "b": "q"},
    {"t": "k", "k": "NOPE"},
    {"t": "txt", "s": "x" * 257},
    {"t": "txt", "s": 5},
    [],
])
def test_bad_messages_raise(msg):
    d, c = ctl()
    with pytest.raises(ValueError):
        c.handle(msg)
    assert d.ev == []


@pytest.mark.parametrize("name,code", [
    ("A", 30), ("Z", 44), ("1", 2), ("0", 11), ("MINUS", 12), ("EQUAL", 13),
    ("GRAVE", 41), ("LEFTBRACE", 26), ("RIGHTBRACE", 27), ("BACKSLASH", 43),
    ("SEMICOLON", 39), ("APOSTROPHE", 40), ("COMMA", 51), ("DOT", 52), ("SLASH", 53),
    ("CAPSLOCK", 58), ("SYSRQ", 99), ("PAGEUP", 104), ("PAGEDOWN", 109), ("INSERT", 110),
])
def test_full_keyboard_keys(name, code):
    d, c = ctl()
    c.handle({"t": "k", "k": name})
    assert d.ev == [(sr.EV_KEY, code, 1), "SYN", (sr.EV_KEY, code, 0), "SYN"]


def test_key_with_modifiers_presses_and_releases_in_order():
    d, c = ctl()
    c.handle({"t": "k", "k": "C", "m": ["CTRL", "SHIFT"]})
    keys = [e for e in d.ev if e != "SYN"]
    assert keys == [(sr.EV_KEY, 29, 1), (sr.EV_KEY, 42, 1),
                    (sr.EV_KEY, 46, 1), (sr.EV_KEY, 46, 0),
                    (sr.EV_KEY, 42, 0), (sr.EV_KEY, 29, 0)]


@pytest.mark.parametrize("mods", [["NOPE"], "CTRL", ["CTRL"] * 5, [1]])
def test_bad_modifiers_raise(mods):
    d, c = ctl()
    with pytest.raises(ValueError):
        c.handle({"t": "k", "k": "C", "m": mods})
    assert d.ev == []


# ---- press and hold / several keys at once ----

K = sr.EV_KEY


def keys(d):
    return [(c, v) for e in d.ev if e != "SYN" for t, c, v in [e] if t == K]


def test_key_down_stays_down_until_up():
    d, c = ctl()
    c.handle({"t": "kd", "k": "BACKSPACE"})
    assert keys(d) == [(14, 1)]  # held: the desktop repeats it
    c.handle({"t": "ku", "k": "BACKSPACE"})
    assert keys(d) == [(14, 1), (14, 0)]
    assert d.ev[-1] == "SYN"


def test_two_keys_held_at_once():
    d, c = ctl()
    for m in ({"t": "kd", "k": "W"}, {"t": "kd", "k": "D"}, {"t": "ku", "k": "W"}, {"t": "ku", "k": "D"}):
        c.handle(m)
    assert keys(d) == [(17, 1), (32, 1), (17, 0), (32, 0)]


def test_held_key_with_modifiers_releases_them_after_the_key():
    d, c = ctl()
    c.handle({"t": "kd", "k": "C", "m": ["CTRL"]})
    assert keys(d) == [(29, 1), (46, 1)]
    c.handle({"t": "ku", "k": "C"})
    assert keys(d) == [(29, 1), (46, 1), (46, 0), (29, 0)]


def test_shared_modifier_stays_down_while_another_key_needs_it():
    d, c = ctl()
    c.handle({"t": "kd", "k": "2", "m": ["SHIFT"]})   # @
    c.handle({"t": "kd", "k": "1", "m": ["SHIFT"]})   # !
    c.handle({"t": "ku", "k": "2"})
    assert (42, 0) not in keys(d)
    c.handle({"t": "ku", "k": "1"})
    assert keys(d) == [(42, 1), (3, 1), (2, 1), (3, 0), (2, 0), (42, 0)]


def test_up_without_down_and_repeat_down_are_ignored():
    d, c = ctl()
    c.handle({"t": "ku", "k": "A"})
    c.handle({"t": "kd", "k": "A"})
    c.handle({"t": "kd", "k": "A"})
    assert keys(d) == [(30, 1)]


def test_at_most_ten_keys_held():
    d, c = ctl()
    for ch in "ABCDEFGHIJKL":
        c.handle({"t": "kd", "k": ch})
    assert len(keys(d)) == 10


def test_release_all_lets_go_of_keys_modifiers_and_buttons():
    d, c = ctl()
    c.handle({"t": "kd", "k": "W"})
    c.handle({"t": "kd", "k": "C", "m": ["CTRL"]})
    c.handle({"t": "b", "b": "l", "d": 1})
    d.ev.clear()
    c.release_all()
    assert sorted(keys(d)) == sorted([(17, 0), (46, 0), (29, 0), (sr.BTN_LEFT, 0)])
    d.ev.clear()
    c.release_all()           # nothing left to release
    assert keys(d) == []


@pytest.mark.parametrize("msg", [{"t": "kd", "k": "NOPE"}, {"t": "ku", "k": 5},
                                 {"t": "kd", "k": "A", "m": ["NOPE"]}])
def test_bad_hold_messages_raise(msg):
    with pytest.raises(ValueError):
        ctl()[1].handle(msg)


def test_typing_a_key_a_finger_still_holds_lets_go_of_it_first():
    # Space pressed while the thumb is still on "h": the fix types "h" again. A second press of
    # a key that is already down is ignored by the kernel, so it must go up first.
    d, c = ctl()
    c.handle({"t": "kd", "k": "H"})
    c.handle({"t": "txt", "s": "he"})
    c.handle({"t": "ku", "k": "H"})   # the finger lifts later: nothing more happens
    H, E = sr.KEYS["H"], sr.KEYS["E"]
    assert keys(d) == [(H, 1), (H, 0), (H, 1), (H, 0), (E, 1), (E, 0)]


def test_text_is_not_typed_with_a_held_shift():
    d, c = ctl()
    c.handle({"t": "kd", "k": "SLASH", "m": ["SHIFT"]})   # "?" still held
    c.handle({"t": "txt", "s": "a"})
    assert keys(d)[-2:] == [(sr.KEYS["A"], 1), (sr.KEYS["A"], 0)]
    assert (sr.KEY_LEFTSHIFT, 0) in keys(d)[:-2]          # Shift went up before the "a"
