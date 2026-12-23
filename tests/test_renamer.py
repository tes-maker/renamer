import ast
import datetime
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from gi.repository import GLib

from renamer import config, i18n
from renamer import naming as n
from renamer.analysis import analyse, clean_filename, find_date, is_generic
from renamer.config import DEFAULT_CATEGORIES as CATS, CATEGORY_FR, DEFAULT_TEMPLATE as T, Config, adopt_old_folder, local_categories
from renamer.watcher import Watcher


@pytest.mark.parametrize("name,ok", [
    ("rapport.pdf", True), ("photo.JPG", True), ("main.c", False), ("lib.rs", False),
    ("x.py", False), ("README.md", False), ("Makefile", False), (".cache.pdf", False),
    ("film.mkv.part", False), ("~$doc.docx", False), ("notes.txt~", False), ("notes.txt", True),
])
def test_candidates(name, ok):
    assert n.is_candidate_name(name) is ok


def test_extra_extensions():
    assert not n.is_candidate_name("a.csv", [".CSV"])


def test_build_name():
    assert n.build_name(T, ".PDF", title="Relevé d'été n°3", date="2024-05-01", category="Impôts",
                        author="EDF") == "2024_Impots_EDF_Releve-d-ete-no3.pdf"
    assert n.build_name(T, ".pdf", title="x", category="Notes") == "Notes_X.pdf"
    assert n.build_name("{date} - {author} - {title}", ".pdf", title="t", date="2024-05") == "2024-05 - T.pdf"
    assert n.build_name("[{year}] {title} (v1)", ".pdf", title="t", date="2024") == "[2024] T (v1).pdf"
    assert n.build_name("{title} ({author})", ".pdf", title="t") == "T.pdf"
    assert n.build_name("[{year}] {title}", ".pdf", title="t") == "T.pdf"
    assert len(n.build_name(T, ".pdf", title="é" * 500, date="2024").encode()) < 255


@pytest.mark.parametrize("template", [T, "{date}_{title}", "{author}_{title}", "{title} - {year}",
                                      "{year}_{title}_{author}", "[{year}] {title}", "{title} ({author})"])
@pytest.mark.parametrize("author", ["", "EDF"])
def test_generated_names_are_conventional(template, author):
    name = n.build_name(template, ".pdf", title="Mon titre", date="2024-05-01",
                        category="Invoice", author=author)
    assert n.is_conventional(name, template, CATS), name


def test_not_conventional():
    for name in ("scan.pdf", "2024_truc.pdf", "2024_Bidule_truc.pdf", "2024 Facture truc.pdf"):
        assert not n.is_conventional(name, T, CATS)


@pytest.mark.parametrize("template,ok", [(T, True), ("{year}", False), ("{title}/{year}", False),
                                         ("{title", False), ("{title}_{foo}", False), (".{title}", False)])
def test_template_error(template, ok):
    assert (n.template_error(template) is None) is ok


def test_rename_never_overwrites(tmp_path):
    (tmp_path / "a.txt").write_text("a")
    (tmp_path / "b.txt").write_text("b")
    out = n.rename_unique(tmp_path / "a.txt", "b.txt")
    assert out.name == "b-2.txt" and out.read_text() == "a"
    assert (tmp_path / "b.txt").read_text() == "b"


def test_excluded_dirs(tmp_path):
    (tmp_path / "proj/docs").mkdir(parents=True)
    (tmp_path / "proj/Cargo.toml").touch()
    (tmp_path / "ok").mkdir()
    assert n.in_excluded_dir(tmp_path / "proj/docs/a.pdf", tmp_path)
    assert not n.in_excluded_dir(tmp_path / "ok/a.pdf", tmp_path)


@pytest.mark.parametrize("text,iso", [
    ("Paris, le 12 février 2024", "2024-02-12"), ("Date : 03/11/2023", "2023-11-03"),
    ("March 5, 2022", "2022-03-05"), ("IMG_20210704_101112", "2021-07-04"), ("le 1er août 2020", "2020-08-01"),
    ("99/99/2020", None), ("tel 0612345678", None),
])
def test_find_date(text, iso):
    found = find_date(text)
    assert (found.isoformat() if found else None) == iso


def test_filename_cleaning():
    assert clean_filename("Relevé_été (1)") == "Relevé été"
    assert clean_filename("rapport-stage_2023") == "rapport stage"
    for g in ("scan_0001", "IMG_20210704", "document(3)", "Sans titre 1", "3f2a9c1e-77aa-4b1c-9d2e-001122334455"):
        assert is_generic(clean_filename(g)), g
    assert not is_generic("Facture EDF")


def test_analyse_filename(tmp_path):
    f = tmp_path / "facture_EDF_2024-03-12.txt"
    f.write_text("rien")
    s = analyse(f, CATS)
    assert (s.category, s.title, s.date) == ("Invoice", "EDF", "2024-03-12")


def test_analyse_content(tmp_path):
    f = tmp_path / "scan0001.txt"
    f.write_text("Contrat de location Dupont\nFait le 2 mai 2021\nLe présent contrat...")
    s = analyse(f, CATS)
    assert s.category == "Contract" and s.date == "2021-05-02" and "Dupont" in s.title


def test_analyse_docx_and_corrupt(tmp_path):
    f = tmp_path / "document1.docx"
    with zipfile.ZipFile(f, "w") as z:
        z.writestr("docProps/core.xml", '<c xmlns:d="u"><d:title>Plan marketing</d:title>'
                                        '<d:created>2022-01-02T10:00:00Z</d:created></c>')
    s = analyse(f, CATS)
    assert s.title == "Plan marketing" and s.date == "2022-01-02"
    for ext in ("docx", "pdf", "jpg"):
        bad = tmp_path / f"casse.{ext}"
        bad.write_bytes(b"\x00garbage")
        assert analyse(bad, CATS).date == datetime.date.today().isoformat()


def test_watcher(tmp_path):
    saved, moved = [], []
    (tmp_path / "proj").mkdir()
    (tmp_path / "proj/Cargo.toml").touch()
    w = Watcher(lambda p: saved.append(os.path.relpath(p, tmp_path)),
                lambda a, b: moved.append(os.path.basename(b)))
    w.start([str(tmp_path)])

    def pump():
        ctx = GLib.MainContext.default()
        while ctx.iteration(False):
            pass
    (tmp_path / "a.txt").write_text("1")
    (tmp_path / "proj/x.pdf").write_text("1")
    (tmp_path / "new/sub").mkdir(parents=True)
    (tmp_path / "new/sub/b.txt").write_text("1")      # created before the watch
    pump()
    assert "a.txt" in saved and "new/sub/b.txt" in saved and "proj/x.pdf" not in saved
    saved.clear()
    (tmp_path / "new/sub/c.txt").write_text("1")
    (tmp_path / "dl.crdownload").write_text("1")
    os.rename(tmp_path / "dl.crdownload", tmp_path / "dl.pdf")
    os.rename(tmp_path / "a.txt", tmp_path / "z.txt")
    os.rename(tmp_path / "new", tmp_path / "renamed")
    pump()
    assert "new/sub/c.txt" in saved and "dl.pdf" in saved and moved == ["z.txt"] and "z.txt" not in saved
    saved.clear()
    (tmp_path / "renamed/sub/d.txt").write_text("1")
    pump()
    assert saved == ["renamed/sub/d.txt"]
    w.stop()


# --- Languages -------------------------------------------------------------
@pytest.fixture(autouse=True)
def english(monkeypatch):
    monkeypatch.setattr(i18n, "LANGUAGE", "en")


@pytest.fixture
def french(monkeypatch, english):
    monkeypatch.setattr(i18n, "LANGUAGE", "fr")


def test_every_string_is_translated():
    found = set()
    for f in Path(i18n.__file__).parent.glob("*.py"):
        for node in ast.walk(ast.parse(f.read_text())):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr" \
                    and isinstance(node.args[0], ast.Constant):
                found.add(node.args[0].value)
    assert found == set(i18n.FR)
    assert all(k.count("{}") == v.count("{}") for k, v in i18n.FR.items())


@pytest.mark.parametrize("env,expected", [("fr_FR.UTF-8", "fr"), ("fr_CA.UTF-8", "fr"),
                                          ("en_US.UTF-8", "en"), ("de_DE.UTF-8", "en"), ("C", "en")])
def test_system_language(env, expected):
    out = subprocess.run([sys.executable, "-c", "from renamer.i18n import LANGUAGE; print(LANGUAGE)"],
                         env={"LC_ALL": env, "PATH": os.environ["PATH"]}, capture_output=True, text=True,
                         cwd=Path(i18n.__file__).parents[1])
    assert out.stdout.strip() == expected, out.stderr


def test_template_field_names(french):
    old = "{annee}_{categorie}_{auteur}_{titre}"
    assert n.canonical_template(old) == T == n.canonical_template(T)
    assert n.local_template(T) == old
    assert "{titre}" in n.template_error("{year}")


def test_french_analysis(tmp_path, french):
    cats = local_categories(CATS)
    assert len(cats) == len(CATS)
    (tmp_path / "facture EDF 2024.txt").write_text("x")
    s = analyse(tmp_path / "facture EDF 2024.txt", cats)
    assert (s.category, s.title, s.date) == ("Facture", "EDF", "2024")
    (tmp_path / "budget.ods").write_text("x")
    assert analyse(tmp_path / "budget.ods", cats).category == "Tableur"


def test_migrates_version_1_0_settings(tmp_path):
    (tmp_path / "config.json").write_text(json.dumps({
        "actif": False, "dossiers": ["/x"], "format": "{annee}_{titre}", "extensions_exclues": ["csv"],
        "categories": {"Paie": ["perso"], "Énergie": ["énergie"]}}))
    (tmp_path / "ignores.json").write_text('["/x/a.pdf"]')
    (tmp_path / "historique.json").write_text('[["/x/a", "/x/b"]]')
    for _ in range(2):      # the second load reads the migrated files
        c = Config(tmp_path, tmp_path)
        assert (c.active, c.folders, c.template, c.extra_excluded) == (False, ["/x"], "{year}_{title}", ["csv"])
        assert set(c.categories) == {"Payslip", "Énergie"}
        assert "perso" in c.categories["Payslip"] and "pay stub" in c.categories["Payslip"]
        assert c.ignored == {"/x/a.pdf"} and c.history == [["/x/a", "/x/b"]]
    assert "actif" not in c.path.read_text()


def test_names_from_the_other_language_are_recognised(tmp_path):
    c = Config(tmp_path, tmp_path)
    assert set(CATEGORY_FR) <= set(c.categories)
    assert n.is_conventional("2024_Facture_EDF.pdf", T, c.known_categories())


def test_adopts_settings_from_the_old_name(tmp_path):
    (tmp_path / "renommeur").mkdir()
    (tmp_path / "renommeur/config.json").write_text("{}")
    assert (adopt_old_folder(tmp_path) / "config.json").exists()
    (tmp_path / "renommeur").mkdir()        # never replaces existing settings
    assert (adopt_old_folder(tmp_path) / "config.json").exists()


def test_folders_inside_a_snap(monkeypatch, tmp_path):
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "snap")
    monkeypatch.setenv("SNAP_REAL_HOME", "/home/me")
    monkeypatch.setattr(config.GLib, "get_user_special_dir", lambda d: {
        GLib.UserDirectory.DIRECTORY_DOCUMENTS: f"{tmp_path}/snap/Documents",
        GLib.UserDirectory.DIRECTORY_DOWNLOAD: "/home/me/Downloads",
        GLib.UserDirectory.DIRECTORY_DESKTOP: "/home/me"}.get(d))
    assert config.default_folders() == ["/home/me/Documents", "/home/me/Downloads"]
