"""Guess title, date and category from the file name, metadata and content."""
import datetime
import os
import re
import subprocess
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from .config import local_category
from .naming import strip_accents

EXT_CATEGORY = {}
for _cat, _exts in {
    "Presentation": "ppt pptx odp key",
    "Spreadsheet": "xls xlsx ods csv tsv",
    "Photo": "jpg jpeg heic heif raw cr2 nef arw dng",
    "Image": "png gif webp svg bmp tif tiff xcf psd kra ico",
    "Video": "mp4 mkv avi mov webm m4v wmv",
    "Audio": "mp3 flac ogg opus wav m4a aac wma",
    "Book": "epub mobi azw3 fb2 cbz cbr",
    "Archive": "zip tar gz tgz bz2 xz 7z rar zst",
}.items():
    EXT_CATEGORY.update(dict.fromkeys(_exts.split(), _cat))

MONTHS = {}
for _n, _names in enumerate(
    ("janvier january janv jan", "fevrier february fevr feb", "mars march mar",
     "avril april avr apr", "mai may", "juin june jun", "juillet july juil jul",
     "aout august aug", "septembre september sept sep", "octobre october oct",
     "novembre november nov", "decembre december dec"), 1):
    MONTHS.update(dict.fromkeys(_names.split(), _n))
_MONTH_RE = "|".join(sorted(MONTHS, key=len, reverse=True))

# Applied to lowercase text without accents.
_ISO = re.compile(r"(?<!\d)((?:19|20)\d\d)([-_. ]?)(0[1-9]|1[0-2])\2(0[1-9]|[12]\d|3[01])(?!\d)")
_DMY = re.compile(r"(?<!\d)(0?[1-9]|[12]\d|3[01])([-_./])(0?[1-9]|1[0-2])\2((?:19|20)\d\d)(?!\d)")
_TEXT_DMY = re.compile(rf"(?<!\d)(\d{{1,2}})(?:er)?[ _-]+({_MONTH_RE})\.?[ _-]+((?:19|20)\d\d)(?!\d)")
_TEXT_MDY = re.compile(rf"(?<![a-z])({_MONTH_RE})\.?[ _-]+(\d{{1,2}}),?[ _-]+((?:19|20)\d\d)(?!\d)")
_YEAR = re.compile(r"(?<!\d)(19[5-9]\d|20\d\d)(?!\d)")

GENERIC = set("""
document documents doc docs sans titre title nom untitled unnamed nouveau nouvelle new fichier file scan
scanned scanner numerisation numeriser img image images photo pic picture dsc dscn dscf pxl vid video
mov whatsapp signal capture ecran screenshot screencast from at de du d le la telechargement download
downloaded copie copy output export tmp test page pages print presentation classeur book feuille
att attachment piece jointe wa final am pm
""".split())


@dataclass
class Suggestion:
    path: str
    title: str = ""
    date: str = ""          # YYYY or YYYY-MM-DD
    category: str = "Document"
    alternatives: list = field(default_factory=list)


def _plausible(y, m, d):
    try:
        found = datetime.date(int(y), int(m), int(d))
    except ValueError:
        return None
    limit = datetime.date.today() + datetime.timedelta(days=366)
    return found if datetime.date(1950, 1, 1) <= found <= limit else None


def find_date(text):
    """First full date in the text, otherwise None."""
    text = strip_accents(text).lower()
    hits = []
    for rx, order in ((_ISO, (1, 3, 4)), (_DMY, (4, 3, 1)), (_TEXT_DMY, (3, 2, 1)), (_TEXT_MDY, (3, 1, 2))):
        for m in rx.finditer(text):
            y, mo, d = (m.group(i) for i in order)
            found = _plausible(y, MONTHS.get(mo, mo), d)
            if found:
                hits.append((m.start(), found))
                break
    return min(hits)[1] if hits else None


def clean_filename(stem):
    """Readable name without dates, "(1)" counters or separators."""
    text = strip_accents(stem)
    for rx in (_ISO, _DMY):
        text = rx.sub(" ", text)
    for rx in (_TEXT_DMY, _TEXT_MDY):
        text = re.sub(rx.pattern, " ", text, flags=re.IGNORECASE)
    # Go back to the accented text if no date was removed.
    if text == strip_accents(stem):
        text = stem
    text = re.sub(r"\(\d+\)|\s-\s*(?:copie|copy)\b", " ", text, flags=re.IGNORECASE)
    text = _YEAR.sub(" ", text.replace("_", " "))
    return re.sub(r"[\s.\-–]+", " ", text).strip()


def is_generic(text):
    words = re.findall(r"[^\W\d_]+|\d+", strip_accents(text).lower())
    if re.fullmatch(r"[0-9a-f]{8}[0-9a-f\- ]{8,}", text.strip().lower()):
        return True
    return not any(len(w) > 1 and not w.isdigit() and w not in GENERIC for w in words)


def _run(*cmd):
    try:
        res = subprocess.run(cmd, capture_output=True, timeout=10)
        return res.stdout.decode("utf-8", "replace")
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _zip_xml(archive, name, limit=5_000_000):
    try:
        if archive.getinfo(name).file_size > limit:
            return None
        return ElementTree.fromstring(archive.read(name))
    except (KeyError, ElementTree.ParseError, OSError, RuntimeError,
            zipfile.BadZipFile, NotImplementedError):
        return None


def _paragraphs(root, tags):
    lines = []
    for node in root.iter():
        if node.tag.rpartition("}")[2] in tags:
            line = "".join(node.itertext()).strip()
            if line:
                lines.append(line)
            if len(lines) >= 200:
                break
    return "\n".join(lines)


def read_metadata(path):
    """Return (title, creation date, leading text); empty values when unknown."""
    path = str(path)
    ext = os.path.splitext(path)[1][1:].lower()
    title, date, text = "", None, ""
    if ext == "pdf":
        info = _run("pdfinfo", "-isodates", path)
        m = re.search(r"^Title:[ \t]*(.+)$", info, re.M)
        title = m.group(1).strip() if m else ""
        m = re.search(r"^CreationDate:\s*(.+)$", info, re.M)
        date = find_date(m.group(1)[:10]) if m else None
        text = _run("pdftotext", "-l", "2", "-layout", path, "-")
    elif ext in {"docx", "xlsx", "pptx", "odt", "ods", "odp", "epub"}:
        try:
            with zipfile.ZipFile(path) as z:
                meta = _zip_xml(z, "meta.xml" if ext.startswith("od") else "docProps/core.xml")
                if meta is not None:
                    for node in meta.iter():
                        tag = node.tag.rpartition("}")[2]
                        if tag == "title":
                            title = (node.text or "").strip()
                        elif tag in ("created", "creation-date"):
                            date = find_date((node.text or "")[:10])
                body = {"docx": "word/document.xml", "pptx": "ppt/slides/slide1.xml",
                        "xlsx": "xl/sharedStrings.xml"}.get(ext, "content.xml")
                root = _zip_xml(z, body)
                if root is not None:
                    text = _paragraphs(root, {"p", "h"} if ext != "xlsx" else {"si"})
        except (OSError, zipfile.BadZipFile):
            pass
    elif ext in {"txt", "md", "csv", "tsv", "rtf"}:
        try:
            with open(path, "rb") as f:
                text = f.read(65536).decode("utf-8", "replace")
        except OSError:
            pass
        if ext == "rtf":
            text = ""  # RTF markup: unusable as is
    elif ext in {"jpg", "jpeg", "tif", "tiff", "webp"}:
        try:
            from PIL import Image
            with Image.open(path) as img:
                exif = img.getexif()
                raw = exif.get_ifd(0x8769).get(0x9003) or exif.get(0x0132) or ""
                date = find_date(str(raw)[:10].replace(":", "-"))
        except Exception:  # Pillow missing or damaged image: only a lost hint
            pass
    return title, date, text[:20000]


def _clean_title(title):
    title = re.sub(r"^Microsoft (Word|PowerPoint|Excel) - ", "", title)
    title = re.sub(r"\.(docx?|odt|pdf|pptx?|xlsx?|tex|indd)$", "", title, flags=re.IGNORECASE)
    return " ".join(title.split())


def first_line(text):
    for line in text.splitlines()[:40]:
        line = " ".join(line.strip(" \t#*=-•").split())
        if 4 <= len(line) <= 90 and not is_generic(line) and sum(c.isalpha() for c in line) > len(line) / 2:
            return line
    return ""


def _count(keyword, text):
    key = re.escape(strip_accents(keyword).lower())
    return len(re.findall(rf"(?<![a-z0-9]){key}s?(?![a-z0-9])", text))


def guess_category(stem, text, ext, categories):
    name = re.sub(r"[_\-]+", " ", strip_accents(stem).lower())
    body = strip_accents(text[:6000]).lower()
    best, best_score = None, 0
    for cat, keywords in categories.items():
        score = 0
        for kw in dict.fromkeys([cat.lower(), *keywords]):
            weight = 1 + kw.count(" ")
            score += 10 * weight * bool(_count(kw.replace("-", " "), name))
            score += weight * min(_count(kw, body), 3)
        if score > best_score:
            best, best_score = cat, score
    # A single isolated word in the content is not enough evidence.
    if best and best_score >= 2:
        return best
    by_ext = local_category(EXT_CATEGORY.get(ext, "Document"))
    return by_ext if by_ext in categories else "Document"


def _drop_category(title, category, categories):
    """"facture EDF" filed under Invoice -> "EDF"."""
    for kw in sorted({category, *categories.get(category, [])}, key=len, reverse=True):
        pattern = re.escape(strip_accents(kw))
        m = re.match(rf"{pattern}s?(?!\w)[\s:\-–]*(?:(?:de|du|des|d'|n°|of|from|for)\s*)?", strip_accents(title), re.I)
        # Offsets only match when stripping accents kept the length; otherwise leave it alone.
        if m and len(strip_accents(title)) == len(title):
            rest = title[m.end():].strip()
            if rest and not is_generic(rest):
                return rest
    return title


def analyse(path, categories):
    path = Path(path)
    ext = path.suffix[1:].lower()
    meta_title, meta_date, text = read_metadata(path)
    category = guess_category(path.stem, text, ext, categories)

    from_name = clean_filename(path.stem)
    titles = []
    for t in (from_name, _clean_title(meta_title), first_line(text)):
        if t and not is_generic(t):
            t = _drop_category(t, category, categories)
            if t.lower() not in (x.lower() for x in titles):
                titles.append(t)
    if not titles:
        titles = [from_name or path.stem]

    date = find_date(path.stem)
    if date:
        date = date.isoformat()
    else:
        limit = datetime.date.today().year + 1
        years = [y for y in _YEAR.findall(path.stem) if int(y) <= limit]
        if years:
            date = years[0]
        else:
            found = find_date(text) or meta_date
            date = (found or datetime.date.fromtimestamp(path.stat().st_mtime)).isoformat()
    return Suggestion(str(path), titles[0], date, category, titles[1:])
