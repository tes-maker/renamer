#!/usr/bin/env bash
# Build dist/renamer_<version>_all.deb (no sudo).
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
id=fr.local.Renamer
version=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' renamer/__init__.py)
maintainer="${MAINTAINER:-tes-maker <85193015+tes-maker@users.noreply.github.com>}"
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
chmod 755 "$root"
umask 022
bin=/usr/bin/renamer

install -d "$root"/{DEBIAN,usr/bin}
install -Dm644 -t "$root/usr/share/renamer/renamer" renamer/*.py
install -Dm644 -t "$root/usr/share/icons/hicolor/scalable/apps" "data/$id.svg"
install -Dm644 -t "$root/usr/share/doc/renamer" README.md README.fr.md
for pair in "$id.desktop:usr/share/applications" "$id.service:usr/share/dbus-1/services" \
            "renamer.service:usr/lib/systemd/user"; do
    file=${pair%%:*} dir=$root/${pair#*:}
    install -d "$dir"
    sed "s|@BIN@|$bin|" "data/$file" > "$dir/$file"
done
cat > "$root$bin" <<'EOF'
#!/bin/sh
PYTHONPATH=/usr/share/renamer exec /usr/bin/python3 -P -m renamer "$@"
EOF
chmod 755 "$root$bin"

cat > "$root/usr/share/doc/renamer/copyright" <<'EOF'
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: Renamer

Files: *
Copyright: 2026 tes-maker
License: GPL-3.0+
 This program is free software: you can redistribute it and/or modify it
 under the terms of the GNU General Public License, version 3 or later, as
 published by the Free Software Foundation. It comes with ABSOLUTELY NO
 WARRANTY.
 .
 Full text: /usr/share/common-licenses/GPL-3
EOF

cat > "$root/DEBIAN/control" <<EOF
Package: renamer
Version: $version
Architecture: all
Maintainer: $maintainer
Installed-Size: $(du -sk "$root/usr" | cut -f1)
Depends: python3 (>= 3.11), python3-gi, gir1.2-gtk-4.0 (>= 4.10), gir1.2-adw-1 (>= 1.4), poppler-utils
Recommends: python3-pil
Homepage: https://github.com/tes-maker/renamer
Section: utils
Priority: optional
Description: suggests a consistent name for saved files
 When a document is saved or downloaded, Renamer offers to rename it with
 its year, category, author and title, guessed locally. Source code is skipped.
 The interface is available in English and French.
EOF

cat > "$root/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = configure ]; then
    py3compile -p renamer /usr/share/renamer || true
    # Start with the session; respects an earlier choice by the administrator.
    deb-systemd-helper --user unmask renamer.service >/dev/null || true
    if deb-systemd-helper --quiet --user was-enabled renamer.service; then
        deb-systemd-helper --user enable renamer.service >/dev/null || true
    else
        deb-systemd-helper --user update-state renamer.service >/dev/null || true
    fi
    # Start (or restart after an upgrade) in sessions already open.
    if [ -d /run/systemd/system ]; then
        deb-systemd-invoke --user daemon-reload >/dev/null 2>&1 || true
        deb-systemd-invoke --user restart renamer.service >/dev/null 2>&1 || true
    fi
fi
EOF
cat > "$root/DEBIAN/prerm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = remove ] && [ -d /run/systemd/system ]; then
    deb-systemd-invoke --user stop renamer.service >/dev/null 2>&1 || true
fi
py3clean -p renamer /usr/share/renamer || true
EOF
cat > "$root/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = purge ] && command -v deb-systemd-helper >/dev/null; then
    deb-systemd-helper --user purge renamer.service >/dev/null || true
    deb-systemd-helper --user unmask renamer.service >/dev/null || true
fi
EOF
chmod 755 "$root"/DEBIAN/{postinst,prerm,postrm}
(cd "$root" && find usr -type f -exec md5sum {} + > DEBIAN/md5sums)

mkdir -p dist
dpkg-deb --root-owner-group --build "$root" "dist/renamer_${version}_all.deb"
