# Steam Remote — design

## Why
Control the Steam Machine's desktop mode (KDE Plasma, Wayland) from a phone:
touchpad mouse + keyboard. KDE Connect exists but doesn't feel smooth. This
should be minimal, instant to connect, and cost the machine nothing.

## Goals
- Phone web page: full-screen touchpad + keyboard button.
- Smooth, low-latency pointer.
- "Auto connect": home-screen icon on the phone opens straight into control.
- Near-zero CPU, zero GPU, tiny memory on the Steam Machine.

## Non-goals
- Gaming-mode controller emulation, screen mirroring, media keys, multiple users,
  an app store app.

## Anti-goals (failure even if it works)
- Any measurable effect on games (CPU, GPU, frame times, input devices in games).
- Breaking on SteamOS updates, or needing packages installed on the read-only system.
- Anyone else on the Wi-Fi being able to control the machine.

## Approaches considered
- **A. Python stdlib server on the Steam Machine serving the page (chosen).**
  No installs, survives updates, kernel-level input works on Wayland.
- B. Node.js / ydotool: extra runtime/daemon on a read-only OS; fragile, no gain.
- C. Hosted page talking to the LAN: browsers block HTTPS→HTTP LAN connections;
  needs cert hacks.

## Design
**Server (`steam-remote.py`, one file, Python stdlib only)**
- asyncio HTTP server on one port (default 8765): serves the page, and upgrades
  `/ws` to a WebSocket (hand-written, ~80 lines, no libraries).
- Fully event-driven: blocks on sockets when idle → 0% CPU. No polling, no timers.
- Virtual mouse + keyboard via `/dev/uinput` (ioctl via `fcntl`), relative
  pointer, buttons, wheel (incl. hi-res), common keys.
- **Devices exist only while a phone is connected**: created on first
  authenticated connection, destroyed when the last one disconnects. In gaming
  mode with no phone connected, nothing extra exists.
- Runs as a systemd system service (root needed for `/dev/uinput`), `Nice=10`,
  small memory limit. Binds the LAN; no GPU use at all.

**Security**
- Random token generated at install, stored in `/etc/steam-remote/token`.
  The install prints the URL `http://<host>.local:8765/#<token>` (+ IP fallback).
  Page keeps the token in localStorage; WebSocket rejects wrong tokens.

**Phone page (single HTML file, no frameworks)**
- Whole screen = touchpad. One-finger drag = move (with mild acceleration),
  tap = left click, two-finger tap = right click, two-finger drag = scroll,
  tap-then-drag = drag/select.
- Moves are batched per animation frame on the phone, so the server sees
  at most ~60 small messages/sec while touching and nothing otherwise.
- Bottom bar: keyboard button (opens native keyboard via hidden input),
  Esc, Tab, Enter, Backspace, arrows, Super.
- Auto-reconnects on wake; tiny status dot. Installable to home screen (manifest).

**Install**
- Copy folder to the Steam Machine, run `sudo ./install.sh`
  (needs `deck` password set via `passwd`). Installs service + token under
  `/etc` and `/opt`-style home path, enables at boot. `uninstall.sh` reverses it.

## Builder's calls
Port number, exact acceleration curve, key layout of the bar, visual style.
