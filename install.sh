#!/usr/bin/env bash
# Install Steam Remote for the current user (no sudo needed on SteamOS).
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.local/share/steam-remote"
UNIT_DIR="$HOME/.config/systemd/user"
SYSTEMCTL="${SYSTEMCTL:-systemctl}"
PORT="${PORT:-8765}"

if [ "$(id -u)" = 0 ] && [ "${ALLOW_ROOT:-}" != 1 ]; then
  echo "Run this as your normal user (e.g. deck), not with sudo." >&2
  exit 1
fi

mkdir -p "$DEST/web" "$UNIT_DIR"
install -m 644 "$SRC/steam_remote.py" "$DEST/"
install -m 755 "$SRC/uninstall.sh" "$DEST/"
install -m 644 "$SRC"/web/* "$DEST/web/"
sed "s#@PORT@#$PORT#" "$SRC/steam-remote.service" > "$UNIT_DIR/steam-remote.service"

# Creates the secret token (first run only) and prints the phone links.
LINKS="$(python3 "$DEST/steam_remote.py" --print-url --port "$PORT")"

"$SYSTEMCTL" --user daemon-reload
"$SYSTEMCTL" --user enable steam-remote.service
"$SYSTEMCTL" --user restart steam-remote.service

if [ -e /dev/uinput ] && [ ! -w /dev/uinput ]; then
  cat >&2 <<'MSG'

WARNING: your user can't write to /dev/uinput, so the mouse/keyboard won't work.
Fix once (needs a sudo password, set one with `passwd`), then log out and back in:
  echo 'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"' | sudo tee /etc/udev/rules.d/60-steam-remote-uinput.rules
  sudo udevadm control --reload && sudo udevadm trigger --name-match=uinput
MSG
fi

echo
echo "Installed. Open one of these on your phone, then 'Add to Home screen':"
echo "$LINKS" | sed 's/^/  /'
