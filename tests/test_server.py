import asyncio
import base64
import json
import os
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import steam_remote as sr  # noqa: E402

TOKEN = "secret-token"


class FakeDev:
    created = []

    def __init__(self):
        self.ev = []
        self.closed = False
        FakeDev.created.append(self)

    def emit(self, t, c, v):
        self.ev.append((t, c, v))

    def syn(self):
        pass

    def close(self):
        self.closed = True


def run(coro):
    return asyncio.run(asyncio.wait_for(coro, 5))


async def start(tmp_path):
    (tmp_path / "index.html").write_text("<h1>pad</h1><script>const VERSION=\"__VERSION__\"</script>")
    (tmp_path / "manifest.json").write_text("{}")
    for name in ("icon-192.png", "icon-512.png", "apple-touch-icon.png"):
        (tmp_path / name).write_bytes(b"\x89PNG")
    for lang in ("en", "nl"):
        (tmp_path / f"words-{lang}.txt").write_text("# list\nthe\n")
    FakeDev.created = []
    srv = sr.Server(TOKEN, tmp_path, device_factory=FakeDev)
    await srv.start("127.0.0.1", 0)
    return srv


async def http_get(port, path, extra=""):
    r, w = await asyncio.open_connection("127.0.0.1", port)
    w.write(f"GET {path} HTTP/1.1\r\nHost: x\r\n{extra}\r\n".encode())
    await w.drain()
    data = await r.read()
    w.close()
    return data


class WS:
    @classmethod
    async def connect(cls, port, token=TOKEN):
        self = cls()
        self.r, self.w = await asyncio.open_connection("127.0.0.1", port)
        key = base64.b64encode(os.urandom(16)).decode()
        self.w.write(
            f"GET /ws?k={token} HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n".encode())
        await self.w.drain()
        head = await self.r.readuntil(b"\r\n\r\n")
        self.status = int(head.split()[1])
        self.head = head.decode()
        self.key = key
        return self

    def send_raw(self, opcode, payload):
        mask = os.urandom(4)
        n = len(payload)
        hdr = bytes([0x80 | opcode])
        if n < 126:
            hdr += bytes([0x80 | n])
        else:
            hdr += bytes([0x80 | 126]) + struct.pack(">H", n)
        body = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.w.write(hdr + mask + body)

    async def send(self, obj):
        self.send_raw(1, json.dumps(obj).encode())
        await self.w.drain()

    async def closed_by_server(self):
        data = await self.r.read()  # read until EOF
        return data


async def wait_for(cond):
    for _ in range(200):
        if cond():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("condition not met")


def test_ws_accept_rfc_example():
    assert sr.ws_accept("dGhlIHNhbXBsZSBub25jZQ==") == "s3pPLMBiTxaQ9kYGzzhZRbK+xOo="


def test_handshake_and_move(tmp_path):
    async def go():
        srv = await start(tmp_path)
        ws = await WS.connect(srv.port)
        assert ws.status == 101
        assert sr.ws_accept(ws.key) in ws.head
        await ws.send({"t": "m", "x": 5, "y": 0})
        await wait_for(lambda: srv.dev and srv.dev.ev)
        assert srv.dev.ev == [(sr.EV_REL, sr.REL_X, 5)]
        srv.close()
    run(go())


def test_ws_rejects_bad_token(tmp_path):
    async def go():
        srv = await start(tmp_path)
        ws = await WS.connect(srv.port, token="wrong")
        assert ws.status == 403
        assert FakeDev.created == []
        srv.close()
    run(go())


def test_one_device_shared_and_destroyed_after_last(tmp_path):
    async def go():
        srv = await start(tmp_path)
        a = await WS.connect(srv.port)
        b = await WS.connect(srv.port)
        await wait_for(lambda: srv.active == 2)
        assert len(FakeDev.created) == 1
        a.w.close()
        await wait_for(lambda: srv.active == 1)
        assert srv.dev is not None and not FakeDev.created[0].closed
        b.w.close()
        await wait_for(lambda: srv.active == 0)
        assert srv.dev is None and FakeDev.created[0].closed
        srv.close()
    run(go())


def test_phone_that_leaves_lets_go_of_its_keys(tmp_path):
    # Two phones share the device; the one that drops must not leave keys stuck.
    async def go():
        srv = await start(tmp_path)
        a = await WS.connect(srv.port)
        b = await WS.connect(srv.port)
        await wait_for(lambda: srv.active == 2)
        await a.send({"t": "kd", "k": "W"})
        await a.send({"t": "b", "b": "l", "d": 1})
        dev = FakeDev.created[0]
        await wait_for(lambda: (sr.EV_KEY, sr.BTN_LEFT, 1) in dev.ev)
        a.w.transport.abort()
        await wait_for(lambda: srv.active == 1)
        assert (sr.EV_KEY, 17, 0) in dev.ev and (sr.EV_KEY, sr.BTN_LEFT, 0) in dev.ev
        assert not dev.closed  # the other phone still uses it
        b.w.close()
        srv.close()
    run(go())


def test_disconnect_releases_and_destroys(tmp_path):
    async def go():
        srv = await start(tmp_path)
        ws = await WS.connect(srv.port)
        await ws.send({"t": "b", "b": "l", "d": 1})
        await wait_for(lambda: srv.dev and srv.dev.ev)
        ws.w.transport.abort()  # phone vanished mid-drag
        await wait_for(lambda: srv.dev is None)
        assert FakeDev.created[0].closed
        srv.close()
    run(go())


def test_close_frame_is_answered(tmp_path):
    async def go():
        srv = await start(tmp_path)
        ws = await WS.connect(srv.port)
        ws.send_raw(8, struct.pack(">H", 1000))
        data = await ws.closed_by_server()
        data = data[2 + data[1]:]  # skip the version announcement
        assert data[0] == 0x88
        await wait_for(lambda: srv.active == 0)
        srv.close()
    run(go())


def test_bad_message_closes_connection_only(tmp_path):
    async def go():
        srv = await start(tmp_path)
        bad = await WS.connect(srv.port)
        bad.send_raw(1, b"{not json")
        await bad.closed_by_server()
        await wait_for(lambda: srv.active == 0)
        good = await WS.connect(srv.port)
        await good.send({"t": "k", "k": "ESC"})
        await wait_for(lambda: srv.dev and srv.dev.ev)
        srv.close()
    run(go())


def test_oversized_frame_closes(tmp_path):
    async def go():
        srv = await start(tmp_path)
        ws = await WS.connect(srv.port)
        ws.send_raw(1, b"x" * 5000)
        await ws.closed_by_server()
        await wait_for(lambda: srv.active == 0)
        srv.close()
    run(go())


def test_static_files(tmp_path):
    async def go():
        srv = await start(tmp_path)
        page = await http_get(srv.port, "/?k=abc")
        assert page.startswith(b"HTTP/1.1 200") and b"<h1>pad</h1>" in page
        assert b"text/html" in page
        for name in ("icon-192.png", "icon-512.png", "apple-touch-icon.png"):
            png = await http_get(srv.port, "/" + name)
            assert png.startswith(b"HTTP/1.1 200") and b"image/png" in png, name
        for bad in ("/../steam_remote.py", "/nope", "/test_server.py", "/icon.svg"):
            resp = await http_get(srv.port, bad)
            assert resp.startswith(b"HTTP/1.1 404"), bad
        srv.close()
    run(go())


def test_page_may_be_kept_by_the_phone(tmp_path):
    # The phone keeps the page, so the app still opens (and says "not connected")
    # while the Steam Machine is off or asleep. Updates come via the version check.
    async def go():
        srv = await start(tmp_path)
        page = await http_get(srv.port, "/?k=abc")
        head = page.split(b"\r\n\r\n", 1)[0].decode().lower()
        assert "cache-control: max-age=" in head
        max_age = int(head.split("max-age=", 1)[1].split()[0].split(",")[0])
        assert max_age >= 30 * 24 * 3600
        srv.close()
    run(go())


def test_word_lists_are_kept_by_the_phone(tmp_path):
    # The page asks for them with its version in the URL, so they can be kept for good.
    async def go():
        srv = await start(tmp_path)
        resp = await http_get(srv.port, "/words-en.txt?v=abc")
        head = resp.split(b"\r\n\r\n", 1)[0].decode().lower()
        assert head.startswith("http/1.1 200") and "text/plain" in head
        assert "cache-control: max-age=31536000" in head
        srv.close()
    run(go())


def test_load_or_create_token(tmp_path):
    f = tmp_path / "cfg" / "token"
    t1 = sr.load_or_create_token(f)
    assert len(t1) >= 32
    assert oct(f.stat().st_mode & 0o777) == "0o600"
    assert sr.load_or_create_token(f) == t1


def test_page_carries_version_and_ws_announces_it(tmp_path):
    async def go():
        srv = await start(tmp_path)
        assert len(srv.version) >= 8
        page = await http_get(srv.port, "/")
        assert b"__VERSION__" not in page
        assert f'VERSION="{srv.version}"'.encode() in page
        ws = await WS.connect(srv.port)
        b1, b2 = await ws.r.readexactly(2)
        assert b1 == 0x81  # FIN + text, unmasked from server
        assert json.loads(await ws.r.readexactly(b2)) == {"v": srv.version}
        srv.close()
    run(go())


def test_version_changes_when_web_files_change(tmp_path):
    async def go():
        a = (await start(tmp_path)).version
        (tmp_path / "index.html").write_text("<h1>new</h1>")
        b = sr.Server(TOKEN, tmp_path, device_factory=FakeDev).version
        assert a != b
    run(go())
