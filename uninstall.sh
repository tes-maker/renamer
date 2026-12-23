#!/usr/bin/env bash
# Remove Renamer; settings and history are kept.
set -euo pipefail
id=fr.local.Renamer
data="${XDG_DATA_HOME:-$HOME/.local/share}"
config="${XDG_CONFIG_HOME:-$HOME/.config}"
systemctl --user disable --now renamer.service 2>/dev/null || true
rm -rf "$data/renamer"
rm -f "$HOME/.local/bin/renamer" "$data/applications/$id.desktop" \
      "$data/dbus-1/services/$id.service" "$data/icons/hicolor/scalable/apps/$id.svg" \
      "$config/systemd/user/renamer.service"
systemctl --user daemon-reload
echo "Uninstalled. Settings kept in $config/renamer"
