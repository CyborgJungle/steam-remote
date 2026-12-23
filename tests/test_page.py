"""End-to-end: real page in mobile Chromium -> real server -> fake input device."""
import asyncio
import json
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import steam_remote as sr  # noqa: E402
from test_server import FakeDev  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="needs node + playwright")
TOKEN = "page-test-token"


@pytest.fixture(scope="module")
def server():
    loop = asyncio.new_event_loop()
    srv = sr.Server(TOKEN, ROOT / "web", device_factory=FakeDev)
    ready = threading.Event()

    def run():
        asyncio.set_event_loop(loop)
        loop.run_until_complete(srv.start("127.0.0.1", 0))
        ready.set()
        loop.run_forever()

    threading.Thread(target=run, daemon=True).start()
    ready.wait(5)
    yield srv
    loop.call_soon_threadsafe(loop.stop)


def scenario(server, name, on_ready=None, device=None):
    """Run a browser scenario. If on_ready is given, it runs when the page prints READY."""
    FakeDev.created = []
    url = f"http://127.0.0.1:{server.port}/?k={TOKEN}"
    args = ["node", str(ROOT / "tests" / "page_scenarios.js"), url, name] + ([device] if device else [])
    p = subprocess.Popen(args,
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True)
    if on_ready:
        assert p.stdout.readline().strip() == "READY"
        on_ready()
        p.stdin.write("go\n")
        p.stdin.flush()
    out, err = p.communicate(timeout=60)
    assert p.returncode == 0, err
    events = [e for d in FakeDev.created for e in d.ev]
    return events, json.loads(out.strip().splitlines()[-1])


def downs(events):
    return [c for t, c, v in events if t == sr.EV_KEY and v == 1]


def moved_x(events):
    return sum(v for t, c, v in events if (t, c) == (sr.EV_REL, sr.REL_X))


def test_pointer_speed_and_acceleration(server):
    slow = moved_x(scenario(server, "slowmove")[0])
    fast = moved_x(scenario(server, "fastmove")[0])
    assert slow >= 80 * 1.9          # slow moves: a bit faster than before (1.6), still precise
    assert fast >= slow * 1.4        # a quick swipe goes much further


def test_drag_moves_pointer(server):
    ev, _ = scenario(server, "drag")
    dx = sum(v for t, c, v in ev if (t, c) == (sr.EV_REL, sr.REL_X))
    dy = sum(v for t, c, v in ev if (t, c) == (sr.EV_REL, sr.REL_Y))
    assert dx >= 60 and dy <= -25  # 50 css px right, 20 up, at least x2
    assert downs(ev) == []  # a drag is not a click


def test_tap_left_clicks(server):
    ev, _ = scenario(server, "tap")
    assert downs(ev) == [sr.BTN_LEFT]


def test_two_finger_tap_right_clicks(server):
    ev, _ = scenario(server, "twofinger")
    assert downs(ev) == [sr.BTN_RIGHT]


def test_two_finger_drag_scrolls(server):
    ev, _ = scenario(server, "scroll")
    hi = sum(v for t, c, v in ev if (t, c) == (sr.EV_REL, sr.REL_WHEEL_HI_RES))
    assert hi < -120  # fingers up = content up = wheel down (natural)
    assert downs(ev) == []


def test_installable_as_web_app(server):
    _, res = scenario(server, "install")
    assert res["errors"] == []          # Chrome: nothing blocks "Install app"
    assert res["manifestErrors"] == []
    assert res["standalone"] == "standalone"
    # iPhone needs a PNG apple-touch-icon (SVG is ignored)
    assert res["touchIcon"] == {"type": "image/png", "w": 180, "h": 180}


def test_app_is_named_steam_remote(server):
    _, res = scenario(server, "install")
    names = {res[k] for k in ("name", "shortName", "title", "appleTitle")}
    assert names == {"Steam Remote"}





def test_stale_page_reloads_itself(server):
    original = server.version

    def update_steam_machine():
        server.version = "newer-page"

    try:
        _, res = scenario(server, "stale", on_ready=update_steam_machine)
    finally:
        server.version = original
    assert res == {"loads": 2, "version": "newer-page"}


def test_opens_and_says_not_connected_when_steam_machine_is_off(server):
    _, res = scenario(server, "offline")
    assert res == {"whileConnected": False, "opened": True, "shownWhenOff": True,
                   "mentionsSteamMachine": True, "recovered": True, "shownAfterRecovery": False}


def test_current_page_does_not_reload(server):
    _, res = scenario(server, "fresh")
    assert res == {"loads": 1, "version": server.version}


def test_touchpad_works_with_keyboard_open(server):
    ev, _ = scenario(server, "tapopen")
    assert downs(ev) == [sr.BTN_LEFT]


def test_scroll_wheel_strip(server):
    ev, _ = scenario(server, "wheel")
    hi = sum(v for t, c, v in ev if (t, c) == (sr.EV_REL, sr.REL_WHEEL_HI_RES))
    assert hi < -120  # roll down = scroll down, like a mouse wheel
    assert downs(ev) == []


def test_hold_left_corner_and_drag(server):
    ev, res = scenario(server, "cornerdrag")
    keys = [(c, v) for t, c, v in ev if t == sr.EV_KEY]
    assert keys == [(sr.BTN_LEFT, 1), (sr.BTN_LEFT, 0)]  # held during the drag, no extra click
    first_down = ev.index((sr.EV_KEY, sr.BTN_LEFT, 1))
    release = ev.index((sr.EV_KEY, sr.BTN_LEFT, 0))
    moved = sum(v for t, c, v in ev[first_down:release] if (t, c) == (sr.EV_REL, sr.REL_X))
    assert moved > 40
    assert res == {"glow": 1}


def test_hold_right_corner(server):
    ev, _ = scenario(server, "cornerright")
    keys = [(c, v) for t, c, v in ev if t == sr.EV_KEY]
    assert keys == [(sr.BTN_RIGHT, 1), (sr.BTN_RIGHT, 0)]


def test_follows_phone_light_and_dark_mode(server):
    _, res = scenario(server, "theme")
    assert res["light"] != res["dark"]
    rgb = [int(x) for x in res["light"][4:-1].split(",")[:3]]
    assert sum(rgb) > 600  # light background in light mode



def test_toolbar_buttons(server):
    _, res = scenario(server, "tools")
    assert res["closed"] == ["toggle", "copy", "paste", "esc", "enter"]
    assert res["kbdHidden"] is True
    assert res["open"] == ["toggle", "full", "copy", "paste", "esc", "enter"]
    assert res["fullNextToToggle"] is True
    assert res["maxQuickWidth"] >= 56  # buttons fill the bar


def test_quick_buttons(server):
    ev, _ = scenario(server, "quick")
    assert downs(ev) == [29, 46, 29, 47, 1, 28]  # Ctrl+C, Ctrl+V, Esc, Enter


def test_hold_copy_paste_for_terminal(server):
    # Konsole and other terminals use Ctrl+Shift+C / Ctrl+Shift+V.
    ev, _ = scenario(server, "termquick")
    assert downs(ev) == [29, 42, 46, 29, 42, 47]


def test_esc_button(server):
    ev, _ = scenario(server, "esc")
    assert downs(ev) == [1]


def test_simple_and_full_layouts_are_not_cramped(server):
    ev, res = scenario(server, "layouts")
    simple, full = res["simple"], res["full"]
    # simple: a phone-style keyboard, qwerty on top, no F-keys
    assert simple[0]["labels"] == list("qwertyuiop")
    assert not any(l and l.startswith("F") and l[1:].isdigit() for r in simple for l in r["labels"])
    # full: F1-F12 in two rows on top, then the simple rows
    assert full[0]["labels"] == [f"F{i}" for i in range(1, 7)]
    assert full[1]["labels"] == [f"F{i}" for i in range(7, 13)]
    for rows in (simple, full):
        assert max(r["n"] for r in rows) <= 10
        assert min(r["min"] for r in rows) >= 30  # px on a 412 px wide phone
    assert res["toolsAboveKbd"] is True
    # More/Less is the circle next to the arrow now, not a key in the bottom row
    assert simple[-1]["labels"] == ["123", "Ctrl", "space", "⏎"]
    assert res["circleSimple"] == {"pressed": "false", "fill": "none"}   # empty circle
    assert res["circleFull"]["pressed"] == "true"
    assert res["circleFull"]["fill"] != "none"                           # filled circle
    assert res["backToSimple"] == 0 and res["hiddenAfter"] is True
    assert downs(ev) == [63, 88]  # F5, F12


def test_number_and_symbol_pages(server):
    ev, _ = scenario(server, "symbols")
    # ! = Shift+1, 7, { = Shift+[, backslash, then back to letters: a
    assert downs(ev) == [42, 2, 8, 42, 26, 43, 30]


def test_sticky_shift_and_ctrl_apply_to_next_key_only(server):
    ev, _ = scenario(server, "sticky")
    assert downs(ev) == [42, 30, 30, 29, 44]  # Shift+A, a, Ctrl+Z


def test_double_tap_shift_is_caps_lock(server):
    ev, _ = scenario(server, "capslock")
    assert downs(ev) == [42, 30, 42, 48, 46]  # A, B, then shift off: c


def test_full_mode_pc_keys(server):
    ev, _ = scenario(server, "fullkeys")
    assert downs(ev) == [15, 56, 125, 111, 105, 103, 108, 106]


def test_scroll_wheel_sits_a_bit_in_from_the_edge(server):
    _, res = scenario(server, "wheelpos")
    assert 18 <= res["fromRight"] <= 40
    assert 24 <= res["fromTop"] <= 80
    assert res["width"] >= 52              # wide enough to scroll comfortably
    assert "repeating" not in res["ridges"]  # a plain glowing area, no animated wheel



PHONES = ["iPhone SE", "iPhone 13", "iPhone 15 Pro Max", "Pixel 7", "Galaxy S9+", "Galaxy S24",
          "iPhone SE landscape", "iPhone 13 landscape", "Pixel 7 landscape"]


@pytest.mark.parametrize("device", PHONES)
def test_fits_screen(server, device):
    _, res = scenario(server, "fit", device=device)
    for state, r in res.items():
        where = f"{device} / {state}: {r}"
        assert not r["overflowX"] and not r["overflowY"], where
        assert r["offscreen"] == 0, where
        assert r["padH"] >= 90, where                       # touchpad stays usable
        assert r["maxGap"] <= 8 and r["edgeL"] <= 4 and r["edgeR"] <= 4, where  # toolbar filled
        assert r["wheelInside"], where
        assert r["clipped"] == [] and r["minToolW"] >= 40, where  # labels readable, easy to hit
        if state != "closed":
            assert r["minKeyW"] >= 26 and r["minKeyH"] >= 28, where



def test_minimal_markers_instead_of_glows(server):
    _, res = scenario(server, "markers")
    assert res == {"left": "L", "right": "R", "arrows": 2, "line": 1, "anyGlow": False}


# Characters that phones (iOS especially) draw as colour emoji instead of text.
EMOJI_PRONE = set("↔↕↖↗↘↙↩↪⌚⌛⌨⏏⏩⏪⏫⏬⏭⏮⏯⏰⏱⏲⏳⏸⏹⏺▪▫▶◀◻◼◽◾☀☁☎☑☝✅✈✉✔✖✨❌❎❓❔❕❗➕➖➗➡⤴⤵⬅⬆⬇⭐")


def test_no_emoji_glyphs_in_page():
    html = (Path(sr.__file__).parent / "web" / "index.html").read_text(encoding="utf-8")
    assert sorted(set(html) & EMOJI_PRONE) == []
    hint = html.split('id="hint"', 1)[1].split("</div>", 1)[0]
    assert '<svg class="ico"' in hint  # the scroll hint uses a drawn icon


def key_events(events):
    return [(c, v) for t, c, v in events if t == sr.EV_KEY]


def test_several_keys_held_at_once(server):
    ev, _ = scenario(server, "multikey")
    assert key_events(ev) == [(17, 1), (32, 1), (32, 0), (17, 0)]  # w down, d down, d up, w up


F_CODES = [59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 87, 88]


@pytest.mark.parametrize("device", ["Pixel 7", "iPhone 13 landscape"])
def test_f_keys_reach_the_steam_machine(server, device):
    ev, _ = scenario(server, "fkeys", device=device)
    assert downs(ev) == F_CODES
    assert [c for c, v in key_events(ev) if v == 0] == F_CODES  # and are let go again


def test_typing_preview_shows_keys_then_fades(server):
    _, res = scenario(server, "typed")
    assert 6000 <= res.pop("fadeMs") <= 9000  # fades slowly
    assert res == {"words": "hi A", "afterBackspace": "hi ", "special": "hi [Ctrl+C][F5][⏎]",
                   "after3s": "hi [Ctrl+C][F5][⏎]", "fullyVisible": True, "afterPause": ""}


# ---- autocorrect ----
BKSP, SPACE, SHIFT = 14, 57, 42
T, E, H = 20, 18, 35


def typed(server, keys, nl=False, device=None):
    ev, res = scenario(server, "type:" + ("@nl:" if nl else "") + keys, device=device)
    res.pop("snaps", None) if not res.get("snaps") else None
    return downs(ev), res


def test_autocorrect_fixes_a_typo_when_the_word_ends(server):
    d, res = typed(server, "T,E,H,SPACE")
    assert d == [T, E, H, BKSP, BKSP, H, E, SPACE]   # "teh " becomes "the ": only "eh" retyped
    assert res == {"typed": "the ", "fixed": 3}                # shown, highlighted


def test_autocorrect_leaves_real_words_alone(server):
    d, _ = typed(server, "T,H,E,SPACE")
    assert d == [T, H, E, SPACE]


def test_autocorrect_keeps_a_capital(server):
    d, _ = typed(server, "SHIFT,T,E,H,SPACE")
    assert d == [SHIFT, T, E, H, BKSP, BKSP, H, E, SPACE]


def test_autocorrect_adds_apostrophes_and_capital_i(server):
    d, _ = typed(server, "D,O,N,T,SPACE,I,SPACE")
    assert d == [32, 24, 49, T, BKSP, 40, T, SPACE,         # don't
                 23, BKSP, SHIFT, 23, SPACE]                  # I


def test_autocorrect_on_punctuation(server):
    d, _ = typed(server, "T,E,H,PAGE=n123,DOT")
    assert d == [T, E, H, BKSP, BKSP, H, E, 52]                # "the."


def test_backspace_right_after_a_fix_undoes_it_and_remembers(server):
    d, _ = typed(server, "T,E,H,SPACE,BACKSPACE,SPACE,T,E,H,SPACE")
    assert d == [T, E, H, BKSP, BKSP, H, E, SPACE,
                 BKSP, BKSP, BKSP, E, H,                       # back to "teh"
                 SPACE, T, E, H, SPACE]                        # and left alone from now on


def test_autocorrect_can_be_switched_off(server):
    d, _ = typed(server, "FULL,AUTO,T,E,H,SPACE,AUTO,T,E,H,SPACE")
    assert d == [T, E, H, SPACE,                               # off: left as typed
                 T, E, H, BKSP, BKSP, H, E, SPACE]              # on again: fixed


def test_autocorrect_knows_dutch_on_a_dutch_phone(server):
    d, _ = typed(server, "Z,I,J,SPACE", nl=True)
    assert d == [44, 23, 36, SPACE]                            # zij is a word
    d, res = typed(server, "A,L,L,E,M,A,L,SPACE", nl=True)
    assert res["typed"].endswith("allemaal ")


def test_autocorrect_stays_out_of_games(server):
    ev, _ = scenario(server, "acmulti")
    assert BKSP not in downs(ev)


def test_autocorrect_fixes_misspellings_that_are_in_the_word_list(server):
    _, res = typed(server, "R,E,A,L,Y,SPACE")             # "realy" is in the subtitles list
    assert res["typed"] == "really "


def test_autocorrect_leaves_names_alone_that_look_like_a_word(server):
    _, res = typed(server, "SHIFT,E,L,D,E,N,SPACE", nl=True)   # not "Leden"
    assert res == {"typed": "Elden ", "fixed": 0}


def test_english_phone_in_the_netherlands_knows_dutch(server):
    ev, res = scenario(server, "type:@ams:O,O,K,SPACE,W,I,L,SPACE")
    assert BKSP not in downs(ev) and res["typed"] == "ook wil "


# ---- suggestion bar: like a phone keyboard ----

def snaps(server, keys, **kw):
    ev, res = scenario(server, "type:" + keys, **kw)
    return downs(ev), res["snaps"]


def screen(events):
    """The text the Steam Machine ends up with. Like the real kernel, a press of a key that
    is already down is dropped."""
    names = {getattr(sr, n): n for n in dir(sr) if n.startswith("KEY_")}
    letters = {code: ch for ch, (code, shift) in sr.CHAR_MAP.items() if not shift}
    down, out = set(), []
    for t, c, v in events:
        if t != sr.EV_KEY:
            continue
        if not v:
            down.discard(c)
            continue
        if c in down:
            continue                      # already down: the kernel ignores it
        down.add(c)
        if c == BKSP:
            out = out[:-1]
        elif c in letters:
            ch = letters[c]
            out.append(ch.upper() if sr.KEY_LEFTSHIFT in down else ch)
        elif names.get(c) not in ("KEY_LEFTSHIFT",):
            out.append(f"<{names.get(c, c)}>")
    return "".join(out)


def test_fast_thumbs_still_get_the_fix(server):
    # Space pressed while the thumb is still on the last letter (very common when typing fast):
    # the fix must still come out right, not "te ".
    ev, _ = scenario(server, "type:T,E,H+SPACE,W,A,S+SPACE")
    assert screen(ev) == "the was "
    ev, _ = scenario(server, "type:I+SPACE,D,O,N,T+SPACE")
    assert screen(ev) == "I don't "


def test_where_you_tap_on_a_key_counts(server):
    # "wae": with the "e" tapped near its bottom-left corner (towards "s"), "was" was meant
    ev, _ = scenario(server, "type:W,A,E@-0.42/0.42,SPACE")
    assert screen(ev) == "was "
    ev, _ = scenario(server, "type:W,A,E,SPACE")             # right in the middle of "e": "we"
    assert screen(ev) == "we "


def test_sloppy_thumbs_still_give_the_right_words(server):
    ev, _ = scenario(server, "type:H,W,L,L,O,SPACE,T,J,A,N,K,SPACE,Y,I,I,SPACE,I,N,T,E,R,E,S,R,I,N,G,SPACE")
    assert screen(ev) == "hello thank you interesting "


@pytest.mark.parametrize("flags", ["@de:", "@off:"])
def test_autocorrect_is_on_for_everyone(server, flags):
    # any phone language, and also if it was switched off with an older version of the app
    ev, _ = scenario(server, "type:" + flags + "T,E,H,SPACE")
    assert screen(ev) == "the "


def test_real_words_are_never_changed(server):
    ev, _ = scenario(server, "type:T,H,U,S,SPACE,T,I,M,E,R,SPACE,V,O,I,C,E,D,SPACE")
    assert screen(ev) == "thus timer voiced "      # not "this time voice"


def test_a_missed_letter_is_fixed(server):
    ev, _ = scenario(server, "type:J,S,T,SPACE,P,R,O,B,A,L,Y,SPACE,T,O,M,O,R,O,W,SPACE")
    assert screen(ev) == "just probably tomorrow "


def test_toolbar_keeps_its_buttons_while_typing(server):
    _, (typing, after) = snaps(server, "T,E,H,SNAP,SPACE,SNAP")
    assert typing["quick"] and after["quick"]   # Copy, Paste, Esc, Enter always stay
