#!/usr/bin/env bash
# Install Renamer for the current user (no sudo).
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
id=fr.local.Renamer
data="${XDG_DATA_HOME:-$HOME/.local/share}"
units="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
bin="$HOME/.local/bin/renamer"

if ! /usr/bin/python3 -c 'import gi; gi.require_version("Gtk","4.0"); gi.require_version("Adw","1"); from gi.repository import Adw' 2>/dev/null \
   || ! command -v pdftotext >/dev/null; then
    echo "Missing packages. First run:"
    echo "  sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 poppler-utils python3-pil"
    exit 1
fi

mkdir -p "$data/renamer/renamer" "$data/applications" "$data/dbus-1/services" \
         "$data/icons/hicolor/scalable/apps" "$units" "$HOME/.local/bin"
install -m 644 renamer/*.py "$data/renamer/renamer/"
install -m 644 "data/$id.svg" "$data/icons/hicolor/scalable/apps/"
sed "s|@BIN@|$bin|" "data/$id.desktop" > "$data/applications/$id.desktop"

cat > "$bin" <<EOF
#!/bin/sh
PYTHONPATH="$data/renamer" exec /usr/bin/python3 -P -m renamer "\$@"
EOF
chmod 755 "$bin"

sed "s|@BIN@|$bin|" "data/$id.service" > "$data/dbus-1/services/$id.service"
sed "s|@BIN@|$bin|" data/renamer.service > "$units/renamer.service"

update-desktop-database "$data/applications" 2>/dev/null || true
gtk-update-icon-cache -qt "$data/icons/hicolor" 2>/dev/null || true
systemctl --user daemon-reload
systemctl --user enable renamer.service
systemctl --user restart renamer.service
echo "Renamer is installed and running. Settings: open “Renamer” from the menu."
