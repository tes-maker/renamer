# Renamer

[Français](README.fr.md)

When you save or download a file, Renamer suggests a consistent name for it:

    scan0001.pdf  →  2024_Invoice_EDF_Electricity-March.pdf
                     year_category_author_title

The notification gives you three choices: **Rename**, **Edit…** (title, year, category, author) or
**Ignore** (don't ask again for this file). Every rename can be undone.

## Installation

Download `renamer_1.3.0_all.deb` from the [releases page](https://github.com/tes-maker/renamer/releases),
then run this in the download folder:

    sudo apt install ./renamer_1.3.0_all.deb

For Ubuntu 24.04 or later. To remove it: `sudo apt remove renamer`.

### From source, without sudo

    ./install.sh

No sudo needed; installs for your account only. The service then starts with every session.
To remove it: `./uninstall.sh`.

### Building the .deb

    ./build-deb.sh
    sudo apt install ./dist/renamer_1.3.0_all.deb

For Ubuntu 24.04 or later, for all users of the computer. If you used `install.sh` before, run
`./uninstall.sh` first. To remove it: `sudo apt remove renamer`.

Set a contact before distributing the package (it will be public):

    MAINTAINER="Name <address@example.com>" ./build-deb.sh

## How it works

- Watches Documents, Downloads, Desktop, Pictures, Videos and Music, subfolders included. You can
  change this in the “Renamer” application.
- Skips source code, configuration files, executables, hidden or temporary files, files without an
  extension, and any project folder (`.git`, `Cargo.toml`, `package.json`…).
- Guesses the title, date and category on your computer, from the file's name, metadata and content
  (PDF, Word, LibreOffice, text, photos). Nothing is sent over the Internet.
- Waits until a file open in LibreOffice is closed. With other programs, close the file before
  renaming it, or it may be recreated under its old name.
- Never overwrites an existing file: `-2`, `-3`… is added if the name is taken.
- Waits at least 10 minutes before suggesting the same file again.
- For a specific file: `renamer path/to/file.pdf`

The interface follows the system language: French if the system is in French, otherwise English.
Built-in categories follow the language; files already named in the other one are still recognised.

Categories and their keywords can be edited in `~/.config/renamer/config.json`, followed by
`systemctl --user restart renamer`.

## Tests

    /usr/bin/python3 -m pytest

## Licence

GPL-3.0 or later, see [LICENSE](LICENSE).
