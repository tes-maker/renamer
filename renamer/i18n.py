"""Translations. English is the source language; French is provided here."""
from gi.repository import GLib

FR = {
    "Watch for saved files": "Surveiller les enregistrements",
    "To rename": "À renommer",
    "Recent renames": "Derniers renommages",
    "Watched folders": "Dossiers surveillés",
    "Subfolders included. Programming projects are skipped.":
        "Sous-dossiers compris. Les projets de programmation sont ignorés.",
    "Add a folder": "Ajouter un dossier",
    "Folder to watch": "Dossier à surveiller",
    "Folder not found": "Dossier introuvable",
    "Stop watching": "Ne plus surveiller",
    "Name format": "Format du nom",
    "Fields: {}": "Champs : {}",
    "Format": "Format",
    "Default format": "Format par défaut",
    "Example": "Exemple",
    "Electricity March": "Électricité mars",
    "Other extensions to skip (e.g. csv zip)": "Autres extensions à ignorer (ex. : csv zip)",
    "Edit": "Modifier",
    "Before: {}": "Avant : {}",
    "Rename file": "Renommer le fichier",
    "Title": "Titre",
    "Year": "Année",
    "Date (YYYY-MM-DD)": "Date (AAAA-MM-JJ)",
    "Category": "Catégorie",
    "New category…": "Nouvelle catégorie…",
    "New category name": "Nom de la nouvelle catégorie",
    "Author or organisation (optional)": "Auteur ou organisme (facultatif)",
    "Open file": "Ouvrir le fichier",
    "Other titles found": "Autres titres trouvés",
    "Don't ask again": "Ne plus demander",
    "Later": "Plus tard",
    "Rename": "Renommer",
    "Fill in the fields": "Complétez les champs",
    "{} files to rename": "{} fichiers à renommer",
    "Click to review them.": "Cliquez pour les passer en revue.",
    "Rename “{}”?": "Renommer « {} » ?",
    "Edit…": "Modifier…",
    "Ignore": "Ignorer",
    "Undo": "Annuler",
    "File renamed": "Fichier renommé",
    "Could not rename": "Renommage impossible",
    "Could not analyse {}: {}": "Analyse impossible de {} : {}",
    "Too many files with the same name": "Trop de fichiers du même nom",
    "Too many folders to watch (fs.inotify.max_user_watches)":
        "Trop de dossiers à surveiller (fs.inotify.max_user_watches)",
    "Unknown field: {}": "Champ inconnu : {}",
    "Unclosed brace": "Accolade non fermée",
    "The format cannot contain “/” or start with a dot":
        "Le format ne peut pas contenir « / » ni commencer par un point",
    "The {} field is required": "Le champ {} est obligatoire",
}


def system_language():
    """"fr" if the system prefers French over English, otherwise "en"."""
    for name in GLib.get_language_names():
        if name[:2] in ("fr", "en"):
            return name[:2]
    return "en"


LANGUAGE = system_language()


def tr(text, *args):
    if LANGUAGE == "fr":
        text = FR.get(text, text)
    return text.format(*args) if args else text
