#!/usr/bin/env bash
# Install or update Steam Remote from GitHub. Run on the Steam Machine (desktop mode):
#   curl -fsSL https://raw.githubusercontent.com/CyborgJungle/steam-remote/main/get.sh | bash
# The remote also runs this by itself when a newer version is on GitHub.
set -euo pipefail
REPO="CyborgJungle/steam-remote"
# Exact version (commit) we're about to install, so the auto-updater knows what's here.
SHA="${STEAM_REMOTE_SHA:-$(curl -fsSL -H 'Accept: application/vnd.github.sha' \
  "https://api.github.com/repos/$REPO/commits/main" 2>/dev/null || true)}"
if [[ ! "$SHA" =~ ^[0-9a-f]{40}$ ]]; then SHA=""; fi
URL="${STEAM_REMOTE_URL:-https://github.com/$REPO/archive/${SHA:-refs/heads/main}.tar.gz}"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
echo "Downloading Steam Remote..."
curl -fsSL "$URL" | tar xz -C "$TMP"
bash "$TMP"/*/install.sh
if [ -n "$SHA" ]; then
  echo "$SHA" > "$HOME/.local/share/steam-remote/VERSION"
fi
