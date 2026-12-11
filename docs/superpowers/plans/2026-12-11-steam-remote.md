# Steam Remote Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Phone web page (touchpad + keyboard) that controls the Steam Machine's desktop through a tiny, idle-silent Python server.

**Architecture:** One stdlib-only Python file runs an asyncio HTTP server that serves a single HTML page and upgrades `/ws` to a WebSocket. Authenticated messages drive one virtual `/dev/uinput` mouse+keyboard that exists only while a phone is connected. Installed as a systemd *user* service (SteamOS tags `/dev/uinput` with `uaccess`, so the `deck` user can open it — no root, no files outside `/home`).

**Tech Stack:** Python ≥3.9 stdlib (asyncio, fcntl, struct, hashlib), vanilla HTML/JS, systemd user unit, pytest + Playwright for tests only.

**Spec:** `docs/design.md`

## Global Constraints
- Server: Python stdlib only; no third-party packages at runtime.
- Zero CPU when idle: no timers, polling, or pings in Python. Dead peers detected by kernel TCP keepalive (idle 30 s, interval 10 s, count 3).
- Virtual device created on first authenticated connection, destroyed when the last connection closes (held buttons/keys released first).
- Default port 8765. Token: 32 url-safe chars, stored in `~/.config/steam-remote/token` (mode 600). Page URL: `http://<host>:8765/?k=<token>`.
- Service: `Nice=10`, `IOSchedulingClass=idle`, `Restart=on-failure`.
- Page: no frameworks, no external requests; move deltas batched per animation frame.

## Review Focus
1. Android/iOS keyboards composing words (autocorrect, swipe typing) → typed text must match what ends up in the box; handled by diffing the hidden input's value, tested in `web.test` (diff function).
2. Characters with no US-keyboard key (emoji, é) → ignored silently, never crash; `test_text_ignores_unmappable`.
3. Phone screen turned off / Wi-Fi drop mid-drag → button released, device removed; `test_disconnect_releases_and_destroys`.
4. Malformed / oversized WebSocket messages → connection closed, server keeps running; `test_bad_message_closes_connection_only`.
5. Wrong or missing token → HTTP 403, no device created; `test_ws_rejects_bad_token`.

---

### Task 1: uinput device layer

**Files:** Create `steam_remote.py` (section "uinput"), Test `tests/test_uinput.py`

**Interfaces — Produces:**
- `class UInputDevice: __init__(self, path="/dev/uinput", opener=os.open)`; `.emit(etype:int, code:int, value:int)`; `.syn()`; `.close()` (releases held keys/buttons, UI_DEV_DESTROY, close fd). Tracks held keys in `self.held: set[int]`.
- Constants `EV_SYN=0 EV_KEY=1 EV_REL=2`, `REL_X=0 REL_Y=1 REL_HWHEEL=6 REL_WHEEL=8 REL_WHEEL_HI_RES=11 REL_HWHEEL_HI_RES=12`, `BTN_LEFT=0x110 BTN_RIGHT=0x111 BTN_MIDDLE=0x112`.
- ioctls: `UI_SET_EVBIT=0x40045564 UI_SET_KEYBIT=0x40045565 UI_SET_RELBIT=0x40045566 UI_DEV_SETUP=0x405C5503 UI_DEV_CREATE=0x5501 UI_DEV_DESTROY=0x5502`. `uinput_setup` = `struct.pack("HHHH80sI", BUS_VIRTUAL=0x06, 0x1209, 0x5354, 1, b"Steam Remote", 0)`; `input_event` = `struct.pack("llHHi", 0, 0, type, code, value)`.
- Tests inject a fake `ioctl` via `UInputDevice(..., ioctl=fn)` and an opener returning a pipe fd.

- [ ] Test `test_create_sequence`: ioctls called include EVBIT for KEY/REL/SYN, KEYBIT for BTN_LEFT and KEY_A(30), RELBIT for REL_WHEEL_HI_RES, then SETUP then CREATE last.
- [ ] Test `test_emit_writes_24_byte_events` and `test_close_releases_held`: after emit(EV_KEY,30,1), close() writes a release (value 0) for 30 and calls DESTROY.
- [ ] Implement; run `pytest tests/test_uinput.py -q` → pass; commit.

### Task 2: Input actions (mouse, scroll, keys, text)

**Files:** Modify `steam_remote.py` (section "actions"), Test `tests/test_actions.py`

**Interfaces — Produces:**
- `KEYS: dict[str,int]` named keys: ESC 1, TAB 15, ENTER 28, BACKSPACE 14, SPACE 57, UP 103, DOWN 108, LEFT 105, RIGHT 106, SUPER 125, DELETE 111, HOME 102, END 107.
- `CHAR_MAP: dict[str, tuple[int,bool]]` US layout char → (keycode, shift) for printable ASCII + `\n`→ENTER.
- `class Controller: __init__(self, dev)`; `handle(msg: dict) -> None` raising `ValueError` on bad input. Messages:
  `{"t":"m","x":int,"y":int}` move; `{"t":"b","b":"l|r|m","d":0|1}` button; `{"t":"c","b":"l|r|m"}` click;
  `{"t":"s","x":int,"y":int}` scroll in hi-res units (120 = one notch; y>0 = up) — emits HI_RES every time and classic WHEEL per accumulated 120;
  `{"t":"k","k":name}` key tap; `{"t":"txt","s":str}` type text (max 256 chars).
  Coordinates clamped to ±2000.
- [ ] Tests (fake dev recording `(type,code,value)` + syns): move, click (down,syn,up,syn), scroll accumulation (60+60 → one REL_WHEEL 1), `A` types shift+30, `test_text_ignores_unmappable` ("é😀a" → only `a`), unknown type → ValueError.
- [ ] Implement; `pytest tests/test_actions.py -q` → pass; commit.

### Task 3: HTTP + WebSocket server with device lifecycle

**Files:** Modify `steam_remote.py` (sections "websocket", "server", `main()`), Test `tests/test_server.py`

**Interfaces — Consumes:** `UInputDevice`, `Controller`. **Produces:**
- `ws_accept(key:str)->str` (RFC 6455; `"dGhlIHNhbXBsZSBub25jZQ=="` → `"s3pPLMBiXxOzsfKXH8HN2tN/A2Q="`).
- `async read_frame(reader)->(opcode:int, payload:bytes)` (client frames must be masked; payload ≤ 4096 else ValueError); `encode_frame(opcode, payload)->bytes`.
- `class Server: __init__(self, token:str, web_dir:Path, device_factory=UInputDevice)`; `async start(host, port)`; `.active` connection count; `.dev` (None when no connections).
- Routes: `GET /` → `web/index.html`, `/manifest.json`, `/icon.svg` (fixed whitelist, else 404); `GET /ws?k=<token>` → 101 upgrade or 403 (`hmac.compare_digest`). Socket gets keepalive per Global Constraints and `TCP_NODELAY`.
- CLI `main()`: `--port 8765 --host 0.0.0.0 --token-file ~/.config/steam-remote/token` (creates token with `secrets.token_urlsafe(24)` if missing, chmod 600); `--print-url` prints URLs (hostname.local + LAN IP) and exits.
- [ ] Tests using a raw asyncio WS client against `Server` on port 0 with fake device factory: handshake value; `test_ws_rejects_bad_token` (403, factory never called); two clients → one device, closing both → `dev is None` and device closed; `test_disconnect_releases_and_destroys` (send button down, drop socket → release written); `test_bad_message_closes_connection_only` (send invalid JSON → that conn closed, new conn still works); static files served, `/../x` → 404.
- [ ] Implement; `pytest -q` → all pass; commit.

### Task 4: Phone page

**Files:** Create `web/index.html`, `web/manifest.json` (no `start_url`, `display: standalone`), `web/icon.svg`; Test `tests/test_page.py` (Playwright, server with fake device).

**Behavior:** token from `?k=` (saved to localStorage; fallback to stored); no token → message "Open the link printed by install.sh". Full-screen pad; status dot (green connected / grey). Gestures: 1-finger move ×1.6 with sub-pixel remainder, sent once per rAF; tap (<200 ms, <8 px) = left click; 2-finger tap = right click; 2-finger drag = scroll (natural direction, ×3 hi-res units per px); double-tap-hold-drag = left button held. Bottom bar: ⌨ (focuses hidden input), Esc, Tab, ←↑↓→, ⌫, ⏎, Super. Hidden input diffed on `input` (`diffText(prev,next)->{back:int, add:str}`), cleared on Enter/blur. WebSocket closes on `visibilitychange` hidden, reconnects on visible / after 1 s backoff on error (no timers while connected).
- [ ] Tests: drag on pad → fake dev receives REL_X/REL_Y; tap → BTN_LEFT down/up; Esc button → key 1; typing "Hi" in hidden input → shift+35, 23; `diffText("helo","hello")` → `{back:1,add:"lo"}`... (exact: common prefix 3 → back 1, add "lo").
- [ ] Implement; `pytest -q` → pass; commit.

### Task 5: Install / uninstall

**Files:** Create `install.sh`, `uninstall.sh`, `steam-remote.service`, `README.md`.
- `install.sh` (run as `deck`, no sudo): copies `steam_remote.py` + `web/` to `~/.local/share/steam-remote/`, unit to `~/.config/systemd/user/`, `systemctl --user daemon-reload && enable --now`; if `/dev/uinput` not writable by user, prints the one sudo udev-rule fallback command; finally prints URL via `--print-url`.
- Unit: `ExecStart=/usr/bin/python3 %h/.local/share/steam-remote/steam_remote.py`, `Nice=10`, `IOSchedulingClass=idle`, `Restart=on-failure`, `WantedBy=default.target`.
- `uninstall.sh`: disable --now, remove unit + share dir (keeps token unless `--purge`).
- [ ] Verify `bash -n` on scripts and `systemd-analyze verify` if available; run install into a temp `HOME` with `SYSTEMCTL=true` override to check file placement; commit.
