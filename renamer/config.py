"""Settings, list of ignored files and rename history."""
import json
import os
from pathlib import Path

from gi.repository import GLib

from . import i18n, snap
from .naming import canonical_template

DEFAULT_TEMPLATE = "{year}_{category}_{author}_{title}"

# Order matters: on equal scores, the first category wins.
# Keywords cover both languages, whatever the interface language.
DEFAULT_CATEGORIES = {
    "Invoice": ["facture", "invoice", "montant ttc", "total ttc", "tva", "reçu", "receipt"],
    "Quote": ["devis", "quotation", "bon pour accord", "quote"],
    "Contract": ["contrat", "contract", "avenant", "convention", "bail", "agreement", "lease"],
    "Bank": ["relevé de compte", "relevé bancaire", "iban", "rib", "bank statement", "account statement"],
    "Tax": ["impôt", "impôts", "avis d'imposition", "taxe foncière", "dgfip", "tax return", "income tax"],
    "Payslip": ["bulletin de paie", "bulletin de salaire", "fiche de paie", "payslip", "pay slip", "pay stub"],
    "Health": ["ordonnance", "mutuelle", "assurance maladie", "médecin", "medical", "prescription"],
    "Insurance": ["assurance", "attestation d'assurance", "sinistre", "insurance", "insurance policy"],
    "Certificate": ["attestation", "certificat", "certificate"],
    "CV": ["cv", "curriculum vitae", "résumé"],
    "Letter": ["lettre", "courrier", "lettre de motivation", "letter", "cover letter", "madame, monsieur"],
    "Report": ["rapport", "report", "compte rendu", "compte-rendu", "mémoire", "meeting minutes"],
    "Course": ["cours", "td", "tp", "exercice", "examen", "lecture notes", "homework", "exam", "syllabus"],
    "Article": ["article", "abstract", "doi", "arxiv"],
    "Manual": ["notice", "manuel", "manual", "datasheet", "user guide", "mode d'emploi"],
    "Notes": ["notes", "todo", "brouillon", "draft"],
    "Screenshot": ["capture d'écran", "capture d’écran", "screenshot", "screencast"],
    "Presentation": [],
    "Spreadsheet": [],
    "Photo": [],
    "Image": [],
    "Video": [],
    "Audio": [],
    "Book": [],
    "Archive": [],
    "Document": [],
}

# French name of each built-in category (identical when missing).
CATEGORY_FR = {
    "Invoice": "Facture", "Quote": "Devis", "Contract": "Contrat", "Bank": "Banque",
    "Tax": "Impots", "Payslip": "Paie", "Health": "Sante", "Insurance": "Assurance",
    "Certificate": "Attestation", "Letter": "Lettre", "Report": "Rapport", "Course": "Cours",
    "Manual": "Notice", "Screenshot": "Capture", "Spreadsheet": "Tableur", "Book": "Livre",
}


def local_category(name):
    """Name of a built-in category in the system language; others are unchanged."""
    if i18n.LANGUAGE == "fr":
        return CATEGORY_FR.get(name, name)
    return {fr: en for en, fr in CATEGORY_FR.items()}.get(name, name)


def local_categories(categories):
    out = {}
    for name, keywords in categories.items():
        target = out.setdefault(local_category(name), [])
        target.extend(k for k in keywords if k not in target)
    return out


def default_folders():
    dirs = GLib.UserDirectory
    found = []
    for d in (dirs.DIRECTORY_DOCUMENTS, dirs.DIRECTORY_DOWNLOAD, dirs.DIRECTORY_DESKTOP,
              dirs.DIRECTORY_PICTURES, dirs.DIRECTORY_VIDEOS, dirs.DIRECTORY_MUSIC):
        path = GLib.get_user_special_dir(d)
        if path and path.startswith(f"{Path.home()}/"):
            path = snap.real_home() + path[len(str(Path.home())):]
        # A disabled XDG folder points to $HOME: do not watch everything.
        if path and path not in (str(Path.home()), snap.real_home()) and path not in found:
            found.append(path)
    return found


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def read_json(path, default):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as err:
        print(f"Cannot read {path} ({err}): using defaults", flush=True)
        try:
            os.replace(path, path.with_name(path.name + ".invalid"))
        except OSError:
            pass
        return default
    return data if isinstance(data, type(default)) else default


# Keys used by version 1.0.
OLD_KEYS = {"actif": "active", "dossiers": "folders", "format": "template",
            "extensions_exclues": "excluded_extensions"}


def adopt_old_folder(base):
    """Before 1.2 the application was called Renommeur: keep its settings and history."""
    old, new = Path(base) / "renommeur", Path(base) / "renamer"
    if old.is_dir() and not new.exists():
        os.rename(old, new)
    return new


class Config:
    def __init__(self, config_dir=None, state_dir=None):
        self.path = Path(config_dir or adopt_old_folder(GLib.get_user_config_dir())) / "config.json"
        state = Path(state_dir or adopt_old_folder(GLib.get_user_state_dir()))
        self.ignored_path = state / "ignored.json"
        self.history_path = state / "history.json"
        for old, new in (("ignores.json", self.ignored_path), ("historique.json", self.history_path)):
            if (state / old).exists() and not new.exists():
                os.replace(state / old, new)
        raw = read_json(self.path, {})
        data = {OLD_KEYS.get(k, k): v for k, v in raw.items()}
        self.active = data.get("active", True)
        self.folders = data.get("folders") or default_folders()
        self.template = canonical_template(data.get("template", DEFAULT_TEMPLATE))
        self.extra_excluded = data.get("excluded_extensions", [])
        self.categories = local_categories(data.get("categories") or DEFAULT_CATEGORIES)
        if "actif" in raw:  # 1.0 file: add the keywords introduced since
            for name, keywords in DEFAULT_CATEGORIES.items():
                known = self.categories.get(local_category(name))
                if known is not None:
                    known.extend(k for k in keywords if k not in known)
        self.ignored = set(read_json(self.ignored_path, []))
        self.history = read_json(self.history_path, [])
        self.save()

    def known_categories(self):
        """Names recognised in files already renamed, whatever the language was then."""
        return {*self.categories, *DEFAULT_CATEGORIES, *CATEGORY_FR.values()}

    def save(self):
        write_json(self.path, {
            "active": self.active,
            "folders": self.folders,
            "template": self.template,
            "excluded_extensions": self.extra_excluded,
            "categories": self.categories,
        })

    def ignore(self, path):
        self.ignored.add(str(path))
        write_json(self.ignored_path, sorted(self.ignored))

    def record(self, old, new):
        self.history = (self.history + [[str(old), str(new)]])[-500:]
        write_json(self.history_path, self.history)

    def forget(self, old, new):
        entry = [str(old), str(new)]
        if entry in self.history:
            self.history.remove(entry)
            write_json(self.history_path, self.history)
