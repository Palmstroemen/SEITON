"""Searching projects by name (core/project_index.py; 2026-12-13): the Headline's magnifier finds
project folders under every root below the home - folders only, never files."""

from pathlib import Path

from core import project_index as pi
from core.brand import META_DIR


def _project(path: Path) -> Path:
    (path / META_DIR).mkdir(parents=True, exist_ok=True)
    (path / META_DIR / "Project.md").write_text("# Project\n")
    return path


def _home(tmp_path):
    home = tmp_path / "home"
    _project(home / "Dokumente")
    _project(home / "Dokumente" / "Gesundheit")
    _project(home / "Dokumente" / "Haus" / "Küche")  # below a plain folder
    _project(home / "Dokumente" / "SEITON")
    _project(home / "Dokumente" / "SEITON" / "SEITON_Test" / "Projekte")  # the test playground: not searched
    _project(home / "Development" / "Tesserakt")
    _project(home / "Development" / "node_modules" / "trap")  # ballast: not searched
    _project(home / ".cache" / "hidden")
    (home / "Dokumente" / "Tess-Notizen.md").write_text("a file, never a hit")
    return home


def test_the_roots_are_the_top_projects_below_the_home(tmp_path):
    home = _home(tmp_path)
    assert pi.search_roots(home) == [home / "Development" / "Tesserakt", home / "Dokumente"]


def test_all_projects_below_the_roots(tmp_path):
    home = _home(tmp_path)
    names = sorted(p.name for p in pi.ProjectIndex(home).projects())
    assert names == ["Dokumente", "Gesundheit", "Küche", "SEITON", "Tesserakt"]


def test_a_name_is_found_wherever_it_lies_best_matches_first(tmp_path):
    home = _home(tmp_path)
    index = pi.ProjectIndex(home)
    hits = index.search("tess")
    assert [h["name"] for h in hits] == ["Tesserakt"]
    assert hits[0]["path"] == str(home / "Development" / "Tesserakt") and hits[0]["way"] == "Development"
    assert [h["name"] for h in index.search("Kü")] == ["Küche"]
    assert index.search("") == [] and index.search("   ") == []


def test_names_that_begin_with_it_come_first():
    found = [Path("/h/Dokumente/Haushalt"), Path("/h/Dokumente/Altes Haus"), Path("/h/Dokumente/Haus")]
    hits = pi.ranked(found, "haus", home=Path("/h"))
    assert [h["name"] for h in hits] == ["Haus", "Haushalt", "Altes Haus"]


def test_the_index_is_read_anew_after_a_while(tmp_path):
    home = _home(tmp_path)
    clock = [0.0]
    index = pi.ProjectIndex(home, max_age=60, now=lambda: clock[0])
    assert not index.search("Neu")
    _project(home / "Dokumente" / "Neu")
    assert not index.search("Neu")  # kept a while
    clock[0] = 61
    assert [h["name"] for h in index.search("Neu")] == ["Neu"]
