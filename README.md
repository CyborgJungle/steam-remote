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

The bottom bar also has Esc, Tab, arrow keys and Super (the "Windows" key).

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
