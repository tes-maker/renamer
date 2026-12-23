# Renamer

[Français](README.fr.md)

When you save or download a file, Renamer suggests a consistent name for it:

    scan0001.pdf  →  2024_Invoice_EDF_Electricity-March.pdf
                     year_category_author_title

The notification gives you three choices: **Rename**, **Edit…** (title, year, category, author) or
**Ignore** (don't ask again for this file). Every rename can be undone.

## Installation

For Ubuntu 24.04 or later. Choose **one** method: two copies on the same computer would conflict.

### .deb package (recommended)

1. Download `renamer_1.3.0_all.deb` from the [releases page](https://github.com/tes-maker/renamer/releases).
2. In the download folder, run:

       sudo apt install ./renamer_1.3.0_all.deb

Renamer starts with your session. Its settings are in the “Renamer” application.
To remove it: `sudo apt remove renamer`.

### Snap

The `save-renamer` snap is being reviewed by the Snap Store and cannot be installed from there yet.
To build and install it yourself, with [Snapcraft](https://snapcraft.io/snapcraft) and
[LXD](https://snapcraft.io/lxd) set up:

    git clone https://github.com/tes-maker/renamer.git
    cd renamer
    snapcraft pack
    sudo snap install --dangerous ./save-renamer_1.3.0_*.snap

`--dangerous` only means that the file does not come from the Store. Open Renamer once: it then
starts with your session. To remove it: `sudo snap remove save-renamer`.

### From source, without sudo

Installs for your account only:

    git clone https://github.com/tes-maker/renamer.git
    cd renamer
    ./install.sh

If packages are missing, the script shows the command that installs them.
To remove it: `./uninstall.sh`.

### Check that it works

1. Save a text file named `invoice test 2024.txt`, with a few words in it, in Documents.
2. Close it and wait about ten seconds: a notification suggests `2024_Invoice_Test.txt`.

Nothing on screen? Turn off “Do Not Disturb” (click the clock at the top of the screen). Suggestions
are also listed in the “Renamer” application.

### Building the .deb

    ./build-deb.sh

The package is created in `dist/`. Before distributing your own version, set a contact (it will be
public):

    MAINTAINER="Name <address@example.com>" ./build-deb.sh

## How it works

- Watches Documents, Downloads, Desktop, Pictures, Videos and Music, subfolders included. You can
  change this in the “Renamer” application.
- Skips source code, configuration files, executables, hidden or temporary files, files without an
  extension, and any project folder (`.git`, `Cargo.toml`, `package.json`…).
- Guesses the title, date and category on your computer, from the file's name, metadata and content
  (PDF, Word, LibreOffice, text, photos). Nothing is sent over the Internet.
- Waits until a file open in LibreOffice or Nextcloud Office/ONLYOFFICE is closed. With other programs, close the file before
  renaming it, or it may be recreated under its old name.
- Never overwrites an existing file: `-2`, `-3`… is added if the name is taken.
- Waits at least 10 minutes before suggesting the same file again.
- For a specific file: `renamer path/to/file.pdf`

The interface follows the system language: French if the system is in French, otherwise English.
Built-in categories follow the language; files already named in the other one are still recognised.

Categories and their keywords can be edited in `~/.config/renamer/config.json`, followed by
`systemctl --user restart renamer`. With the snap, the file is
`~/snap/save-renamer/current/.config/renamer/config.json`; log out and back in afterwards.

## Tests

    /usr/bin/python3 -m pytest

## Licence

GPL-3.0 or later, see [LICENSE](LICENSE).
