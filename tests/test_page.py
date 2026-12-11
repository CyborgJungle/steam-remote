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


def scenario(server, name, on_ready=None):
    """Run a browser scenario. If on_ready is given, it runs when the page prints READY."""
    FakeDev.created = []
    url = f"http://127.0.0.1:{server.port}/?k={TOKEN}"
    p = subprocess.Popen(["node", str(ROOT / "tests" / "page_scenarios.js"), url, name],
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


def test_drag_moves_pointer(server):
    ev, _ = scenario(server, "drag")
    dx = sum(v for t, c, v in ev if (t, c) == (sr.EV_REL, sr.REL_X))
    dy = sum(v for t, c, v in ev if (t, c) == (sr.EV_REL, sr.REL_Y))
    assert dx >= 60 and dy <= -25  # 50 css px right, 20 up, x1.6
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


def test_esc_button(server):
    ev, _ = scenario(server, "esc")
    assert downs(ev) == [1]


def test_typing(server):
    ev, _ = scenario(server, "type")
    # H = shift + 35, i = 23, then Backspace (14), Enter (28)
    assert downs(ev) == [42, 35, 23, 14, 28]


def test_diff_text(server):
    _, res = scenario(server, "diff")
    assert res == [{"back": 1, "add": "lo"}, {"back": 1, "add": "d"}, {"back": 1, "add": ""}]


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


def test_bar_layout(server):
    _, res = scenario(server, "bar")
    assert res == ["kb", "ESC", "ENTER", "BACKSPACE", "LEFT", "RIGHT", "fn", "SUPER"]


def test_bar_keys_send(server):
    ev, _ = scenario(server, "barkeys")
    assert downs(ev) == [28, 14, 105, 106, 125]


def test_function_key_panel(server):
    ev, res = scenario(server, "fkeys")
    assert res == {"hiddenBefore": True, "hiddenAfter": True, "count": 12}
    assert downs(ev) == [63, 88]  # F5, F12


def test_stale_page_reloads_itself(server):
    original = server.version

    def update_steam_machine():
        server.version = "newer-page"

    try:
        _, res = scenario(server, "stale", on_ready=update_steam_machine)
    finally:
        server.version = original
    assert res == {"loads": 2, "version": "newer-page"}


def test_current_page_does_not_reload(server):
    _, res = scenario(server, "fresh")
    assert res == {"loads": 1, "version": server.version}
