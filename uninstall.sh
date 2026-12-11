#!/usr/bin/env bash
# Remove Steam Remote. Pass --purge to also delete the secret token.
set -euo pipefail
SYSTEMCTL="${SYSTEMCTL:-systemctl}"
"$SYSTEMCTL" --user disable --now steam-remote.service 2>/dev/null || true
rm -f "$HOME/.config/systemd/user/steam-remote.service"
"$SYSTEMCTL" --user daemon-reload 2>/dev/null || true
rm -rf "$HOME/.local/share/steam-remote"
if [ "${1:-}" = "--purge" ]; then
  rm -rf "$HOME/.config/steam-remote"
fi
echo "Steam Remote removed."
