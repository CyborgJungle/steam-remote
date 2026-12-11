#!/usr/bin/env bash
# Install or update Steam Remote from GitHub. Run on the Steam Machine (desktop mode):
#   curl -fsSL https://raw.githubusercontent.com/CyborgJungle/steam-remote/main/get.sh | bash
set -euo pipefail
URL="${STEAM_REMOTE_URL:-https://github.com/CyborgJungle/steam-remote/archive/refs/heads/main.tar.gz}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
echo "Downloading Steam Remote..."
curl -fsSL "$URL" | tar xz -C "$TMP"
bash "$TMP/steam-remote-main/install.sh"
