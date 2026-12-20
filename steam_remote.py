#!/usr/bin/env python3
"""Steam Remote: control a Linux desktop from a phone browser.

Python standard library only. Idle cost is zero: the process just sleeps in
the event loop until a phone sends something. A virtual mouse+keyboard
(/dev/uinput) exists only while at least one phone is connected.
"""
import argparse
import asyncio
import base64
import fcntl
import hashlib
import hmac
import json
import os
import secrets
import socket
import struct
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

# ---------------------------------------------------------------- uinput ---

EV_SYN, EV_KEY, EV_REL = 0, 1, 2
REL_X, REL_Y, REL_HWHEEL, REL_WHEEL = 0, 1, 6, 8
REL_WHEEL_HI_RES, REL_HWHEEL_HI_RES = 11, 12
BTN_LEFT, BTN_RIGHT, BTN_MIDDLE = 0x110, 0x111, 0x112
BUS_VIRTUAL = 0x06

UI_SET_EVBIT = 0x40045564
UI_SET_KEYBIT = 0x40045565
UI_SET_RELBIT = 0x40045566
UI_DEV_SETUP = 0x405C5503
UI_DEV_CREATE = 0x5501
UI_DEV_DESTROY = 0x5502

_EVENT = struct.Struct("llHHi")  # struct input_event on 64-bit Linux


class UInputDevice:
    """One virtual device that is both a relative mouse and a full keyboard."""

    def __init__(self, path="/dev/uinput", opener=os.open, ioctl=fcntl.ioctl):
        self._ioctl = ioctl
        self.held = set()
        self.fd = opener(path, os.O_WRONLY | os.O_NONBLOCK)
        try:
            for ev in (EV_SYN, EV_KEY, EV_REL):
                ioctl(self.fd, UI_SET_EVBIT, ev)
            for code in list(range(1, 249)) + [BTN_LEFT, BTN_RIGHT, BTN_MIDDLE]:
                ioctl(self.fd, UI_SET_KEYBIT, code)
            for rel in (REL_X, REL_Y, REL_WHEEL, REL_HWHEEL, REL_WHEEL_HI_RES, REL_HWHEEL_HI_RES):
                ioctl(self.fd, UI_SET_RELBIT, rel)
            setup = struct.pack("HHHH80sI", BUS_VIRTUAL, 0x1209, 0x5354, 1, b"Steam Remote", 0)
            ioctl(self.fd, UI_DEV_SETUP, setup)
            ioctl(self.fd, UI_DEV_CREATE, 0)
        except BaseException:
            os.close(self.fd)
            raise

    def emit(self, etype, code, value):
        if etype == EV_KEY:
            (self.held.add if value else self.held.discard)(code)
        os.write(self.fd, _EVENT.pack(0, 0, etype, code, value))

    def syn(self):
        self.emit(EV_SYN, 0, 0)

    def close(self):
        if self.fd is None:
            return
        try:
            if self.held:
                for code in sorted(self.held):
                    self.emit(EV_KEY, code, 0)
                self.syn()
            self._ioctl(self.fd, UI_DEV_DESTROY, 0)
        finally:
            os.close(self.fd)
            self.fd = None

# --------------------------------------------------------------- actions ---

KEY_LEFTSHIFT = 42
KEYS = {
    "ESC": 1, "TAB": 15, "ENTER": 28, "BACKSPACE": 14, "SPACE": 57,
    "UP": 103, "DOWN": 108, "LEFT": 105, "RIGHT": 106, "SUPER": 125,
    "DELETE": 111, "HOME": 102, "END": 107,
    **{f"F{i}": 58 + i for i in range(1, 11)}, "F11": 87, "F12": 88,
    "MINUS": 12, "EQUAL": 13, "GRAVE": 41, "LEFTBRACE": 26, "RIGHTBRACE": 27,
    "BACKSLASH": 43, "SEMICOLON": 39, "APOSTROPHE": 40, "COMMA": 51, "DOT": 52,
    "SLASH": 53, "CAPSLOCK": 58, "SYSRQ": 99, "PAGEUP": 104, "PAGEDOWN": 109,
    "INSERT": 110,
}
MODIFIERS = {"CTRL": 29, "SHIFT": 42, "ALT": 56, "ALTGR": 100, "SUPER": 125}

BUTTONS = {"l": BTN_LEFT, "r": BTN_RIGHT, "m": BTN_MIDDLE}
MAX_DELTA = 2000
MAX_TEXT = 256
NOTCH = 120  # hi-res wheel units per classic wheel click


def _build_char_map():
    """US layout: character -> (keycode, needs_shift)."""
    m = {" ": (57, False), "\n": (28, False), "\t": (15, False)}
    rows = [
        (2, "1234567890-=", "!@#$%^&*()_+"),
        (16, "qwertyuiop[]", "QWERTYUIOP{}"),
        (30, "asdfghjkl;'`", 'ASDFGHJKL:"~'),
        (43, "\\zxcvbnm,./", "|ZXCVBNM<>?"),
    ]
    for first, plain, shifted in rows:
        for i, (p, s) in enumerate(zip(plain, shifted)):
            m[p] = (first + i, False)
            m[s] = (first + i, True)
    return m


CHAR_MAP = _build_char_map()
KEYS.update({ch.upper(): CHAR_MAP[ch][0] for ch in "abcdefghijklmnopqrstuvwxyz0123456789"})


def _int(v):
    if type(v) is not int:
        raise ValueError("expected integer")
    return max(-MAX_DELTA, min(MAX_DELTA, v))


class Controller:
    """Turns phone messages (dicts) into input events on a device."""

    MAX_HELD = 10  # keys one phone can hold down at the same time

    def __init__(self, dev):
        self.dev = dev
        self._wheel = [0, 0]  # leftover hi-res units: [vertical, horizontal]
        self._held = {}       # held key code -> modifier codes pressed with it
        self._mods = {}       # modifier code -> number of held keys using it
        self._buttons = set() # mouse buttons this phone holds down

    def handle(self, msg):
        if not isinstance(msg, dict):
            raise ValueError("message must be an object")
        handler = getattr(self, "_on_" + str(msg.get("t")), None)
        if handler is None:
            raise ValueError("unknown message type")
        handler(msg)

    def _on_m(self, msg):
        x, y = _int(msg.get("x")), _int(msg.get("y"))
        if x:
            self.dev.emit(EV_REL, REL_X, x)
        if y:
            self.dev.emit(EV_REL, REL_Y, y)
        self.dev.syn()

    def _button(self, msg):
        b = BUTTONS.get(msg.get("b"))
        if b is None:
            raise ValueError("unknown button")
        return b

    def _on_b(self, msg):
        b = self._button(msg)
        down = bool(msg.get("d"))
        (self._buttons.add if down else self._buttons.discard)(b)
        self.dev.emit(EV_KEY, b, 1 if down else 0)
        self.dev.syn()

    def _on_c(self, msg):
        self._tap(self._button(msg))

    def _on_s(self, msg):
        x, y = _int(msg.get("x")), _int(msg.get("y"))
        for i, (val, hi, lo) in enumerate(((y, REL_WHEEL_HI_RES, REL_WHEEL),
                                           (x, REL_HWHEEL_HI_RES, REL_HWHEEL))):
            if not val:
                continue
            self.dev.emit(EV_REL, hi, val)
            self._wheel[i] += val
            notches = int(self._wheel[i] / NOTCH)  # truncate toward zero
            if notches:
                self._wheel[i] -= notches * NOTCH
                self.dev.emit(EV_REL, lo, notches)
        self.dev.syn()

    @staticmethod
    def _key(msg):
        """The key and modifier codes of a key message."""
        code = KEYS.get(msg.get("k"))
        if code is None:
            raise ValueError("unknown key")
        mods = msg.get("m", [])
        if not isinstance(mods, list) or len(mods) > 4:
            raise ValueError("bad modifiers")
        mod_codes = [MODIFIERS.get(m) if isinstance(m, str) else None for m in mods]
        if None in mod_codes:
            raise ValueError("unknown modifier")
        return code, mod_codes

    def _on_k(self, msg):
        """Tap a key, optionally while holding modifiers: {"k": "C", "m": ["CTRL"]}."""
        code, mod_codes = self._key(msg)
        for m in mod_codes:
            self.dev.emit(EV_KEY, m, 1)
        self._tap(code)
        for m in reversed(mod_codes):
            self.dev.emit(EV_KEY, m, 0)
        if mod_codes:
            self.dev.syn()

    def _on_kd(self, msg):
        """Press and hold a key (with modifiers) until its "ku". Several can be held at once;
        the desktop repeats a held key by itself."""
        code, mod_codes = self._key(msg)
        if code in self._held or len(self._held) >= self.MAX_HELD:
            return
        for m in mod_codes:
            if not self._mods.get(m):
                self.dev.emit(EV_KEY, m, 1)
            self._mods[m] = self._mods.get(m, 0) + 1
        self._held[code] = mod_codes
        self.dev.emit(EV_KEY, code, 1)
        self.dev.syn()

    def _on_ku(self, msg):
        code = KEYS.get(msg.get("k"))
        if code is None:
            raise ValueError("unknown key")
        self._let_go(code)

    def _let_go(self, code):
        mod_codes = self._held.pop(code, None)
        if mod_codes is None:
            return
        self.dev.emit(EV_KEY, code, 0)
        for m in reversed(mod_codes):
            self._mods[m] -= 1
            if not self._mods[m]:
                del self._mods[m]
                self.dev.emit(EV_KEY, m, 0)
        self.dev.syn()

    def release_all(self):
        """The phone is gone: let go of everything it was holding."""
        for code in list(self._held):
            self._let_go(code)
        for b in sorted(self._buttons):
            self.dev.emit(EV_KEY, b, 0)
        if self._buttons:
            self._buttons.clear()
            self.dev.syn()

    def _on_txt(self, msg):
        s = msg.get("s")
        if not isinstance(s, str) or len(s) > MAX_TEXT:
            raise ValueError("bad text")
        for code in list(self._held):   # text is typed as is: no held key or Shift in the way
            self._let_go(code)
        for ch in s:
            hit = CHAR_MAP.get(ch)
            if hit is None:
                continue  # no key for it on a US keyboard: skip
            code, shift = hit
            if shift:
                self.dev.emit(EV_KEY, KEY_LEFTSHIFT, 1)
            self._tap(code)
            if shift:
                self.dev.emit(EV_KEY, KEY_LEFTSHIFT, 0)
                self.dev.syn()

    def _tap(self, code):
        if code in self._held:      # still held by a finger: a second press would be ignored
            self._let_go(code)
        self.dev.emit(EV_KEY, code, 1)
        self.dev.syn()
        self.dev.emit(EV_KEY, code, 0)
        self.dev.syn()

# ------------------------------------------------------------- websocket ---

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX_FRAME = 4096
OP_TEXT, OP_CLOSE, OP_PING, OP_PONG = 1, 8, 9, 10


def ws_accept(key):
    return base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()


async def read_frame(reader):
    """Read one client frame. Returns (opcode, payload). Raises ValueError."""
    b1, b2 = await reader.readexactly(2)
    if not b1 & 0x80 or not b2 & 0x80:
        raise ValueError("fragmented or unmasked frame")
    n = b2 & 0x7F
    if n == 126:
        n = struct.unpack(">H", await reader.readexactly(2))[0]
    elif n == 127:
        n = struct.unpack(">Q", await reader.readexactly(8))[0]
    if n > MAX_FRAME:
        raise ValueError("frame too large")
    mask = await reader.readexactly(4)
    data = await reader.readexactly(n)
    key = int.from_bytes((mask * (n // 4 + 1))[:n], "big")
    return b1 & 0x0F, (int.from_bytes(data, "big") ^ key).to_bytes(n, "big")


def encode_frame(opcode, payload=b""):
    n = len(payload)
    if n < 126:
        head = bytes([0x80 | opcode, n])
    else:
        head = bytes([0x80 | opcode, 126]) + struct.pack(">H", n)
    return head + payload


# ---------------------------------------------------------------- server ---

STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/manifest.json": ("manifest.json", "application/manifest+json"),
    "/icon-192.png": ("icon-192.png", "image/png"),
    "/icon-512.png": ("icon-512.png", "image/png"),
    "/apple-touch-icon.png": ("apple-touch-icon.png", "image/png"),
    # Autocorrect word lists (FrequencyWords, CC BY-SA 4.0), loaded by the phone page.
    "/words-en.txt": ("words-en.txt", "text/plain; charset=utf-8"),
    "/words-nl.txt": ("words-nl.txt", "text/plain; charset=utf-8"),
}


def web_version(web_dir):
    """Short hash of the phone page files: changes whenever they change."""
    h = hashlib.sha1()
    for name in sorted({f for f, _ in STATIC.values()}):
        path = Path(web_dir) / name
        if path.exists():
            h.update(name.encode() + b"\0" + path.read_bytes())
    return h.hexdigest()[:12]


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def _tune_socket(sock):
    """Low latency, and let the kernel (not Python timers) detect dead phones."""
    if sock is None:
        return
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, 30)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, 10)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, 3)
    except (OSError, AttributeError):
        pass


class Server:
    def __init__(self, token, web_dir, device_factory=UInputDevice, updater=None):
        self.token = token
        self.updater = updater
        self._update_task = None
        self.web_dir = Path(web_dir)
        self.device_factory = device_factory
        self.version = web_version(self.web_dir)
        self.active = 0
        self.dev = None
        self.port = None
        self._server = None

    async def start(self, host, port):
        self._server = await asyncio.start_server(self._client, host, port)
        self.port = self._server.sockets[0].getsockname()[1]

    def close(self):
        if self._server:
            self._server.close()
        if self.dev:
            self.dev.close()
            self.dev = None

    # -- device lifecycle: exists only while a phone is connected --
    def _acquire(self):
        if self.dev is None:
            self.dev = self.device_factory()
            log("phone connected: virtual input device created")
            if self.updater:  # a phone just showed up: good moment to look for updates
                self._update_task = asyncio.ensure_future(self.updater.check())
        self.active += 1

    def _release(self):
        self.active -= 1
        if self.active == 0 and self.dev is not None:
            dev, self.dev = self.dev, None
            dev.close()
            log("last phone disconnected: virtual input device removed")

    async def _client(self, reader, writer):
        _tune_socket(writer.get_extra_info("socket"))
        try:
            head = await reader.readuntil(b"\r\n\r\n")
            lines = head.decode("latin-1").split("\r\n")
            method, target = lines[0].split(" ")[:2]
            headers = {}
            for line in lines[1:]:
                k, _, v = line.partition(":")
                headers[k.strip().lower()] = v.strip()
            url = urlsplit(target)
            if method != "GET":
                await self._respond(writer, 405, b"")
            elif url.path == "/ws":
                await self._websocket(reader, writer, url, headers)
            else:
                await self._static(writer, url.path)
        except (asyncio.IncompleteReadError, asyncio.LimitOverrunError,
                ConnectionError, ValueError, UnicodeError):
            pass
        finally:
            writer.close()

    async def _respond(self, writer, status, body, ctype="text/plain", extra=""):
        reason = {200: "OK", 403: "Forbidden", 404: "Not Found",
                  405: "Method Not Allowed", 503: "Service Unavailable"}[status]
        writer.write(
            f"HTTP/1.1 {status} {reason}\r\nContent-Type: {ctype}\r\n"
            f"Content-Length: {len(body)}\r\nConnection: close\r\n{extra}\r\n".encode()
            + body)
        await writer.drain()

    async def _static(self, writer, path):
        entry = STATIC.get(path)
        if entry is None:
            await self._respond(writer, 404, b"not found")
            return
        body = (self.web_dir / entry[0]).read_bytes()
        cache = "no-cache"
        if entry[0] == "index.html":
            body = body.replace(b"__VERSION__", self.version.encode())
            # The phone may keep the page, so the app still opens (and says "not
            # connected") while the Steam Machine is off or asleep. A newer page is
            # picked up through the version check on the WebSocket.
            cache = "max-age=31536000"
        elif entry[0].startswith("words-"):
            cache = "max-age=31536000"  # the page asks for them with its version in the URL
        await self._respond(writer, 200, body, entry[1], f"Cache-Control: {cache}\r\n")

    async def _websocket(self, reader, writer, url, headers):
        token = parse_qs(url.query).get("k", [""])[0]
        key = headers.get("sec-websocket-key", "")
        if not key or not hmac.compare_digest(token.encode(), self.token.encode()):
            await self._respond(writer, 403, b"forbidden")
            return
        try:
            self._acquire()
        except OSError as e:
            log(f"cannot open /dev/uinput: {e}")
            await self._respond(writer, 503, b"cannot open /dev/uinput")
            return
        ctl = None
        try:
            writer.write(
                "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                f"Connection: Upgrade\r\nSec-WebSocket-Accept: {ws_accept(key)}\r\n\r\n"
                .encode())
            # Tell the phone which page version is current; an old page reloads itself.
            writer.write(encode_frame(OP_TEXT, json.dumps({"v": self.version}).encode()))
            await writer.drain()
            ctl = Controller(self.dev)  # this phone's own held keys and buttons
            while True:
                op, payload = await read_frame(reader)
                if op == OP_TEXT:
                    ctl.handle(json.loads(payload))
                elif op == OP_PING:
                    writer.write(encode_frame(OP_PONG, payload))
                elif op == OP_CLOSE:
                    writer.write(encode_frame(OP_CLOSE, payload[:2]))
                    await writer.drain()
                    break
                elif op != OP_PONG:
                    raise ValueError("unsupported opcode")
        except (ValueError, OSError) as e:  # bad message or device error
            if not isinstance(e, (ConnectionError, asyncio.IncompleteReadError)):
                log(f"closing connection: {e}")
        finally:
            if ctl is not None and self.dev is not None:
                try:
                    ctl.release_all()
                except OSError:
                    pass
            self._release()


# --------------------------------------------------------------- updates ---

REPO = "CyborgJungle/steam-remote"
LATEST_URL = f"https://api.github.com/repos/{REPO}/commits/main"
GET_SH_URL = f"https://raw.githubusercontent.com/{REPO}/main/get.sh"


def fetch_latest_commit():
    req = urllib.request.Request(LATEST_URL, headers={
        "Accept": "application/vnd.github.sha", "User-Agent": "steam-remote"})
    with urllib.request.urlopen(req, timeout=5) as r:
        sha = r.read(100).decode().strip()
    return sha if len(sha) == 40 and all(c in "0123456789abcdef" for c in sha) else ""


def start_update():
    """Run get.sh outside this service, so restarting the service doesn't kill it."""
    subprocess.Popen(
        ["systemd-run", "--user", "--collect", "--quiet", "--unit=steam-remote-update",
         "bash", "-c", f"curl -fsSL {GET_SH_URL} | bash"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Updater:
    """Asks GitHub for the newest version when a phone connects (at most every
    10 minutes). No timers: costs nothing while nobody uses the remote."""

    INTERVAL = 600

    def __init__(self, version_file, fetch_latest=fetch_latest_commit,
                 run_update=start_update, clock=time.monotonic):
        self.version_file = Path(version_file)
        self.fetch_latest = fetch_latest
        self.run_update = run_update
        self.clock = clock
        self._last = None

    async def check(self):
        now = self.clock()
        if self._last is not None and now - self._last < self.INTERVAL:
            return False
        self._last = now
        try:
            latest = (await asyncio.to_thread(self.fetch_latest) or "").strip()
        except Exception as e:  # offline, GitHub down, rate limited...
            log(f"update check skipped: {e}")
            return False
        try:
            installed = self.version_file.read_text().strip()
        except OSError:
            installed = ""
        if not latest or latest == installed:
            return False
        log(f"new version {latest[:7]} on GitHub: updating")
        try:
            self.run_update()
        except OSError as e:
            log(f"update failed to start: {e}")
            return False
        return True


# ------------------------------------------------------------------ main ---

DEFAULT_TOKEN_FILE = Path.home() / ".config" / "steam-remote" / "token"


def load_or_create_token(path):
    path = Path(path)
    if path.exists():
        return path.read_text().strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(24)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(token + "\n")
    return token


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # no packet is sent
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def urls(port, token):
    return [f"http://{lan_ip()}:{port}/?k={token}",
            f"http://{socket.gethostname()}.local:{port}/?k={token}"]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Phone touchpad + keyboard for this computer")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--token-file", default=str(DEFAULT_TOKEN_FILE))
    ap.add_argument("--print-url", action="store_true", help="print the phone link and exit")
    ap.add_argument("--auto-update", action="store_true",
                    help="when a phone connects, install a newer version from GitHub")
    args = ap.parse_args(argv)
    token = load_or_create_token(args.token_file)
    if args.print_url:
        print("\n".join(urls(args.port, token)))
        return

    async def serve():
        here = Path(__file__).resolve().parent
        updater = Updater(here / "VERSION") if args.auto_update else None
        srv = Server(token, here / "web", updater=updater)
        await srv.start(args.host, args.port)
        log(f"steam-remote listening on port {srv.port}")
        try:
            await asyncio.Event().wait()  # sleep forever: no timers, no polling
        finally:
            srv.close()

    try:
        asyncio.run(serve())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
