"""Rules: which files to handle, and how the conventional name is built."""
import ctypes
import errno
import os
import re
import unicodedata
from pathlib import Path

from . import i18n
from .i18n import tr

# Source code, configuration and technical files: never suggested.
EXCLUDED_EXT = set("""
c h cc cpp cxx hpp hh hxx ino s asm rs py pyi pyx pyc ipynb js mjs cjs jsx ts tsx vue svelte
java class jar kt kts scala groovy gradle go rb php pl pm lua r jl m mm swift cs fs vb dart ex exs
erl hrl hs ml mli clj lisp el scm zig nim v sv vhd vhdl d f f90 f95 pas sql sh bash zsh fish ps1
bat cmd awk sed html htm css scss sass less xml xsl xsd json jsonl json5 yaml yml toml ini cfg conf
env properties lock cmake mk make mak ninja dockerfile tf proto graphql patch diff map wasm
tex sty cls bib bst aux toc fls synctex qml ui glade po pot mo rst
o a so ko dll exe bin elf hex uf2 out obj lib dylib pdb rlib rmeta db sqlite sqlite3 log pid sock
deb rpm appimage snap flatpak flatpakref iso img dmg msi apk vmdk qcow2 vdi
desktop service pem key crt cer csr p12 pfx kdbx gpg asc sig torrent
kicad_pro kicad_sch kicad_pcb kicad_mod kicad_sym kicad_prl gbr drl
""".split())
TEMP_EXT = set("part partial crdownload download tmp temp swp swo swx bak old kate-swp".split())
EXCLUDED_STEMS = {"readme", "license", "licence", "changelog", "contributing", "authors",
                  "requirements", "cmakelists", "claude", "agents", "todo"}
EXCLUDED_DIRS = {"node_modules", "__pycache__", "venv", "env", "target", "build", "dist",
                 "site-packages", "lost+found"}
PROJECT_MARKERS = {".git", ".hg", ".svn", "Cargo.toml", "package.json", "pyproject.toml",
                   "setup.py", "requirements.txt", "CMakeLists.txt", "Makefile", "makefile",
                   "go.mod", "pom.xml", "build.gradle", "build.gradle.kts", "platformio.ini",
                   "composer.json", "Gemfile", "meson.build"}

FIELDS = {
    "year": r"\d{4}", "month": r"\d{2}", "day": r"\d{2}", "date": r"\d{4}(?:-\d{2}){0,2}",
    "author": r"[^_/]+", "title": r"[^_/]+", "category": None,
}

FIELD_FR = {"year": "annee", "month": "mois", "day": "jour", "date": "date",
            "category": "categorie", "author": "auteur", "title": "titre"}


def _rename_fields(template, names):
    return re.sub(r"\{(\w+)\}", lambda m: "{%s}" % names.get(m[1], m[1]), template)


def canonical_template(template):
    """Accept the French field names too; settings always store the English ones."""
    return _rename_fields(template, {fr: en for en, fr in FIELD_FR.items()})


def local_template(template):
    return _rename_fields(template, FIELD_FR) if i18n.LANGUAGE == "fr" else template


def is_temporary(name):
    ext = name.rpartition(".")[2].lower() if "." in name else ""
    return name.startswith((".", "~$")) or name.endswith("~") or ext in TEMP_EXT


def is_candidate_name(name, extra_excluded=()):
    if is_temporary(name):
        return False
    stem, ext = os.path.splitext(name)
    ext = ext[1:].lower()
    if not ext or ext in EXCLUDED_EXT or ext in {e.lower().lstrip(".") for e in extra_excluded}:
        return False
    return stem.lower() not in EXCLUDED_STEMS


def dir_is_excluded(path):
    """Hidden or technical folder, or root of a programming project."""
    name = os.path.basename(path)
    if name.startswith(".") or name in EXCLUDED_DIRS:
        return True
    return any(os.path.lexists(os.path.join(path, m)) for m in PROJECT_MARKERS)


def in_excluded_dir(path, root):
    """True if a folder between root (itself not tested) and the file is to be skipped."""
    current = os.path.dirname(str(path))
    root = str(root).rstrip("/")
    while current != root and current.startswith(root + "/"):
        if dir_is_excluded(current):
            return True
        current = os.path.dirname(current)
    return False


def strip_accents(text):
    for a, b in (("n°", "no"), ("N°", "No"), ("œ", "oe"), ("Œ", "Oe"), ("æ", "ae"), ("Æ", "Ae"), ("ß", "ss")):
        text = text.replace(a, b)
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c))


def slug(text, limit=80):
    """"Relevé d'été n°3" -> "Releve-d-ete-no3"."""
    words = re.sub(r"[\W_]+", "-", strip_accents(text)).strip("-")
    if len(words) > limit:
        cut = words[:limit + 1].rpartition("-")[0]
        words = cut or words[:limit]
    return words[:1].upper() + words[1:]


def split_date(text):
    """2024, 2024-03 or 2024-03-12 -> (year, month, day), otherwise None."""
    m = re.fullmatch(r"(\d{4})(?:-(0[1-9]|1[0-2])(?:-(0[1-9]|[12]\d|3[01]))?)?", text.strip())
    return tuple(g or "" for g in m.groups()) if m else None


def _tokens(template):
    return [t for t in re.split(r"(\{\w+\})", template) if t]


def template_error(template):
    names = re.findall(r"\{(\w*)\}", template)
    unknown = [n for n in names if n not in FIELDS]
    if unknown:
        return tr("Unknown field: {}", "{%s}" % unknown[0])
    rest = re.sub(r"\{\w+\}", "", template)
    if "{" in rest or "}" in rest:
        return tr("Unclosed brace")
    if "/" in rest or template.startswith("."):
        return tr("The format cannot contain “/” or start with a dot")
    if "title" not in names:
        return tr("The {} field is required", local_template("{title}"))
    return None


def _assemble(template, values, literal=str):
    """Fill in the fields; an empty field disappears along with its separator."""
    out, sep, started, seen, last = "", "", False, False, ""
    for tok in _tokens(template):
        if not tok.startswith("{"):
            sep = sep or tok
            continue
        last = values[tok[1:-1]]
        if last:
            # Text following an empty first field is only a separator.
            out += (literal(sep) if started or not seen else "") + last
            sep, started = "", True
        elif not started:
            sep = ""
        seen = True
    return out + (literal(sep) if last else "")


def build_name(template, ext, *, title, date="", category="", author=""):
    year, month, day = split_date(date) or ("", "", "")
    out = _assemble(template, {
        "year": year, "month": month, "day": day,
        "date": "-".join(p for p in (year, month, day) if p),
        "title": slug(title), "category": slug(category, 30), "author": slug(author, 40),
    })
    ext = ext.lower()
    return out.encode()[:240 - len(ext.encode())].decode(errors="ignore") + ext


def is_conventional(name, template, categories):
    stem = os.path.splitext(name)[0]
    cats = "|".join(re.escape(slug(c, 30)) for c in categories)
    fields = {**FIELDS, "category": f"(?:{cats})" if cats else r"[^_/]+"}
    return any(re.fullmatch(_assemble(template, {**fields, "author": author}, re.escape), stem, re.I)
               for author in (fields["author"], ""))


_libc = ctypes.CDLL(None, use_errno=True)


def rename_noreplace(src, dst):
    """Rename without ever overwriting an existing file (FileExistsError)."""
    src, dst = os.fsencode(src), os.fsencode(dst)
    AT_FDCWD, RENAME_NOREPLACE = -100, 1
    if _libc.renameat2(AT_FDCWD, src, AT_FDCWD, dst, RENAME_NOREPLACE) == 0:
        return
    err = ctypes.get_errno()
    if err in (errno.EINVAL, errno.ENOSYS, errno.ENOTSUP):  # older file system
        if os.path.lexists(dst):
            raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), os.fsdecode(dst))
        os.rename(src, dst)
        return
    raise OSError(err, os.strerror(err), os.fsdecode(src))


def rename_unique(path, new_name):
    """Rename within the same folder, adding -2, -3… if the name is taken."""
    path = Path(path)
    if path.name == new_name:
        return path
    stem, ext = os.path.splitext(new_name)
    for n in range(1, 1000):
        target = path.with_name(new_name if n == 1 else f"{stem}-{n}{ext}")
        try:
            rename_noreplace(path, target)
            return target
        except FileExistsError:
            if target == path:
                return path
    raise FileExistsError(errno.EEXIST, tr("Too many files with the same name"), new_name)
