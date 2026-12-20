# Steam Remote

Use your phone as a **touchpad and keyboard** for your Steam Machine in desktop mode.
It runs in your phone's browser and saves to your home screen like an app.
There's no app store app to install.

<p>
  <img src="docs/screenshot.png" alt="Dark mode: touchpad with scroll line and L / R corners, phone-style keyboard" width="240">
  <img src="docs/screenshot-full.png" alt="Full keyboard with F1 to F12, Tab, Alt, Super, Del and arrow keys" width="240">
  <img src="docs/screenshot-light.png" alt="Light mode with the keyboard closed: a big touchpad" width="240">
</p>
<p>
  <img src="docs/screenshot-landscape.png" alt="Landscape: wide keyboard with one row of F-keys" width="732">
</p>

- **Smooth:** a live connection with low lag, and the pointer moves at the phone screen's own rate.
  Move slowly for precision; a quick swipe crosses the whole screen.
- **Light:** one small Python program using only Python's built-in libraries, with nothing extra to install.
  When idle it uses **no CPU** and never touches the GPU (about 20 MB of memory), so it won't
  affect your games.
- **Out of the way:** the virtual mouse and keyboard only exist while your phone is connected.
- **Private:** your link has a secret key in it. Without that key nobody else on your Wi‑Fi can use it.
- **Self-updating:** when you open the app, the Steam Machine checks GitHub for a newer
  version, installs it, and your phone reloads with it. No reinstalling.
- **Light and dark mode:** follows your phone's setting.
- **Any phone:** iPhone and Android, portrait and landscape.

Works on the Steam Machine and Steam Deck (SteamOS), and on most other Linux desktops
(KDE, GNOME; Wayland or X11) that use systemd and have Python 3.

---

## Install

On the Steam Machine, switch to **desktop mode** and open **Konsole**: click the app
launcher in the bottom-left, type `Konsole`, press Enter. If you have no keyboard,
press **Steam + X** for the on-screen keyboard. Then paste this and press Enter
(in Konsole, paste is **Ctrl+Shift+V**):

```bash
curl -fsSL https://raw.githubusercontent.com/CyborgJungle/steam-remote/main/get.sh | bash
```

When it finishes it shows your phone link, for example:

```
http://192.168.1.50:8765/?k=Abc123...
```

It starts automatically every time the Steam Machine boots. No `sudo` or password needed.

<details>
<summary>Install without the command (download a ZIP instead)</summary>

1. On this page, click the green **Code** button and choose **Download ZIP**.
2. In Konsole:
   ```bash
   cd ~/Downloads && python3 -m zipfile -e steam-remote-main.zip . && bash steam-remote-main/install.sh
   ```
</details>

## Put it on your phone

Your phone must be on the **same Wi‑Fi** as the Steam Machine. Open your link, then:

- **iPhone (Safari):** tap **Share**, then **Add to Home Screen**.
- **Android (Chrome):** tap **⋮**, then **Add to Home screen**, then **Install**.

From then on, tap the icon and you're connected. The green dot in the corner means connected.

<details>
<summary>Android: it only makes a shortcut, or opens with an address bar?</summary>

Chrome only installs full-screen apps from secure (`https`) sites. Your Steam Machine uses
plain `http`, so tell Chrome to trust it:

1. In Chrome, open `chrome://flags/#unsafely-treat-insecure-origin-as-secure`
2. Set it to **Enabled** and type your link's start in the box, e.g. `http://192.168.1.50:8765`
3. Tap **Relaunch**, open your link again and choose **Install**.
</details>

## Updates

Updates install themselves. When you open the app on your phone, the Steam Machine asks
GitHub whether there's a newer version (at most once every 10 minutes). If there is, it
installs it, restarts, and your phone reloads with it a few seconds later.
It only checks while you're using the remote, never in the background.

To update by hand anyway, run the install command again. Your link and key stay the same:

```bash
curl -fsSL https://raw.githubusercontent.com/CyborgJungle/steam-remote/main/get.sh | bash
```

## Using it

| On the touchpad | Does |
|---|---|
| drag one finger | move the pointer. Slow = precise, a quick swipe goes far |
| tap | left click |
| two-finger tap | right click |
| two-finger drag | scroll |
| three-finger tap | middle click |
| tap, then touch again and drag | click-and-drag / select text |
| hold the **L** corner (bottom-left) | hold the left button. Move with another finger to drag items |
| hold the **R** corner (bottom-right) | hold the right button |
| drag along the **scroll line** (top-right) | scroll: drag down to scroll down, like a mouse wheel |

| Buttons at the bottom | |
|---|---|
| ⌃ / ⌄ | open / close the keyboard |
| ○ / ● | (keyboard open) simple / full keyboard |
| Copy, Paste | tap: Ctrl+C, Ctrl+V. **Hold**: Ctrl+Shift+C, Ctrl+Shift+V (for Konsole and other terminals) |
| Esc | Escape |
| Enter | Enter, e.g. to confirm a dialog without opening the keyboard |

The **keyboard** looks like your phone's: letters, with **123** and **#+=** for numbers and
symbols. **⇧** capitalises the next letter. Tap it twice quickly for caps lock.
**Ctrl** applies to the next key, so for Ctrl+Z tap **Ctrl**, then **z**.

Keys work like a real keyboard: **hold** one to repeat it (Backspace, the arrow keys), or
press **several at once**, for example W and D in a game. What you type shows just above the
keyboard and slowly fades, so you can check it without looking up at the screen.

Tap the **circle** next to the arrow for the PC keys: F1–F12, Tab, Alt, ❖ (Super, opens
the app menu), Del, the arrow keys and **Auto** (autocorrect on/off). A filled circle means the full keyboard is showing. The touchpad keeps working while the keyboard is open.

**Autocorrect** fixes small typos when a word ends (space, Enter or punctuation), like
*teh* → *the*, *becuase* → *because* or *dont* → *don't*. The fixed word lights up blue in
the typing preview. While you type, a suggestion bar replaces Copy/Paste/Esc/Enter, like
on a phone keyboard:

- the **blue** word is what space will put in; tap your own word (in quotes) to keep it
  exactly as typed;
- the other buttons finish the word for you;
- right after a fix, tap your own word, or press **⌫**, to get it back. That word is then
  left alone from then on.

The usual buttons come back when you stop typing or touch the touchpad.

Autocorrect knows English, plus Dutch on a Dutch phone or in the Netherlands and Belgium. Turn it off with **Auto** in the full keyboard, for passwords, code or games.
It runs on your phone; the Steam Machine only receives the corrected keys.

Works on iPhone and Android, in portrait and landscape. Turn the phone sideways for a wider
keyboard, which shows the F-keys in one row.

In Konsole and other terminals, **hold** Copy or Paste until it flashes blue. A normal tap
sends Ctrl+V, which a terminal shows as `^`.

## Troubleshooting

- **Show my link again:**
  ```bash
  python3 ~/.local/share/steam-remote/steam_remote.py --print-url
  ```
- **The page won't load:** check that the phone and the Steam Machine are on the same Wi‑Fi. If the
  Steam Machine's IP changed, show the link again (above). To stop that happening, give it a
  fixed IP in your router's settings ("DHCP reservation").
- **"Not connected":** the Steam Machine is off, asleep or on another network. Wake it up
  (power button or a controller button) and the app connects by itself within a few seconds.
  The app still opens while the Steam Machine is off, because your phone keeps a copy of it.
- **Pointer too fast or too slow:** on the Steam Machine, open **System Settings → Mouse & Touchpad**
  and change the pointer speed. The phone uses that setting too.
- **Is it running?**
  ```bash
  systemctl --user status steam-remote --no-pager
  ```
- **Logs:**
  ```bash
  journalctl --user -u steam-remote -n 50 --no-pager
  ```
- **Connected (green dot) but the mouse doesn't move:** the installer prints a one-time fix if
  your user can't create a virtual mouse and keyboard (`/dev/uinput`).
- **Typing:** text is typed using a US keyboard layout. Characters that layout can't type, like emoji, are skipped.
- **New secret key** (if you shared your link by accident):
  ```bash
  rm ~/.config/steam-remote/token && curl -fsSL https://raw.githubusercontent.com/CyborgJungle/steam-remote/main/get.sh | bash
  ```

## Uninstall

```bash
bash ~/.local/share/steam-remote/uninstall.sh
```

Add `--purge` to also delete your secret key.

---

## How it works

- `steam_remote.py` is a small web server that uses only Python's built-in libraries. It serves the
  phone page and accepts a live connection (a WebSocket) on port 8765. It waits
  for messages without any timers or polling, which is why it uses no CPU while idle.
- When the first phone connects, it checks GitHub for a newer version (at most every
  10 minutes; installed version is in `~/.local/share/steam-remote/VERSION`).
  It also creates a virtual mouse and keyboard with Linux's
  `/dev/uinput`, so it works on Wayland and X11 alike. When the last phone disconnects it removes
  them again, and releases any held keys or buttons first.
- It runs as a systemd **user** service at low CPU and disk priority
  (`~/.config/systemd/user/steam-remote.service`). Everything lives in your home folder, so
  SteamOS updates don't remove it.
- The phone sends pointer movement at most once per screen refresh, and only while a finger is down.

| File | Purpose |
|---|---|
| `steam_remote.py` | the server: web, WebSocket, virtual input device |
| `web/` | the phone app (one HTML file, manifest, icons) |
| `get.sh` | one-command install / update from GitHub |
| `install.sh`, `uninstall.sh` | install as a user service / remove it |
| `tests/` | automated tests (pytest; browser tests use Playwright) |

### Development

```bash
python3 -m pytest tests -q
```

The browser tests need Node.js with Playwright and Chromium.

The app icons are built from `tools/icon-source.png` with `python3 tools/make_icons.py` (needs Pillow).
The screenshots in `docs/` are made with `node tools/screenshots.js`.
The autocorrect word lists are rebuilt with `python3 tools/make_wordlists.py`.

## License

MIT, see [LICENSE](LICENSE).

The autocorrect word lists `web/words-en.txt` and `web/words-nl.txt` come from
[FrequencyWords](https://github.com/hermitdave/FrequencyWords) by Hermit Dave, built from
OpenSubtitles 2018, and are licensed [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
