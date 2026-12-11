# Steam Remote

Use your phone as a touchpad and keyboard for your Steam Machine's desktop mode
(or any Linux desktop, Wayland or X11). Open a web page on your phone. There's
no app to install.

- **Light:** one Python file using only the standard library, with nothing to install.
  When idle it uses no CPU and never touches the GPU (about 20 MB of memory).
  It runs at the lowest CPU and disk priority.
- **Out of the way:** the virtual mouse and keyboard exist only while your phone
  is connected. Locking your phone or closing the page removes them.
- **Private:** the link has a secret key in it. Without that key nobody on your
  Wi‑Fi can control the machine.

## Install (on the Steam Machine, desktop mode)

1. Copy this folder to the Steam Machine (or `git clone` it).
2. Open **Konsole** in that folder and run:

   ```bash
   ./install.sh
   ```

3. It prints a link like `http://192.168.1.50:8765/?k=…`. Open it on your phone
   and choose **Add to Home Screen**. From then on, tap the icon and you're connected.

It starts automatically every time the Steam Machine starts. No `sudo` needed.

### Save it as an app on your phone

- **iPhone (Safari):** open the link, tap **Share**, then **Add to Home Screen**. It opens
  full screen like an app, with its own icon.
- **Android (Chrome):** open the link, tap **⋮**, then **Add to Home screen** and choose
  **Install**. If Chrome only offers a shortcut, or the app opens with an address bar,
  that's because the link is plain `http`. To fix it:
  1. In Chrome, open `chrome://flags/#unsafely-treat-insecure-origin-as-secure`
  2. Turn it **Enabled** and type your link's address (e.g. `http://192.168.1.50:8765`) in the box.
  3. Tap **Relaunch**, then open the link again and **Install**.

### Updates

The phone app updates itself. Whenever the Steam Machine has a newer version, the app
reloads with it the next time it connects. Nothing to reinstall on the phone.

## Using it

| Gesture | Does |
|---|---|
| drag one finger | move the pointer |
| tap | left click |
| two-finger tap | right click |
| two-finger drag | scroll |
| three-finger tap | middle click |
| tap, then touch again and drag | click-and-drag / select |
| ⌨ | open the phone keyboard |

The bottom bar has Esc, Enter, Backspace, ← →, **Fn** (shows F1–F12) and ❖ (opens the app menu).

The green dot in the corner means you're connected.

## Troubleshooting

- **Page won't load:** your phone and the Steam Machine must be on the same Wi‑Fi.
  If the IP changed, run `python3 ~/.local/share/steam-remote/steam_remote.py --print-url`
  for the new link. To stop that happening, give the Steam Machine a fixed
  IP address in your router's settings.
- **Connects but the mouse doesn't move:** the installer prints a one-time fix if your
  user can't access `/dev/uinput`.
- **Logs:** `journalctl --user -u steam-remote -f`
- **Typing:** text is typed with a US keyboard layout. Characters that layout can't type, like emoji, are skipped.

## Uninstall

```bash
./uninstall.sh
```

Add `--purge` to also delete the secret key.
