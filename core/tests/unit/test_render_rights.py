"""The note before building (docs/Designdokument.md, "Exporting fixes what the exporter sees ...
But it says what is in it"): when the built file lies where people read it who may not read its
source, the note names the source's readers and the others. A note, never a refusal."""

from pathlib import Path

import pytest

from core.brand import META_DIR, env_name
from core.render import rights_note, rights_note_text

ACLS = (
    "# Permissions\n\n"
    "## Folder\n- /{Folder}/: read, write\n\n"
    "## Admin\n- /*: read, write\n\n"
    "## Buchhalter\n- /finanz/: read, write\n\n"
    "## Entwickler\n- /work/: read, write\n\n"
    "## Alle\n- /info/: read\n\n"
    "# Users\nAnna: Admin\nKarl: Entwickler, Buchhalter, Alle\nMia: Entwickler, Alle\n"
)


@pytest.fixture(autouse=True)
def _templates_of_the_project(monkeypatch):
    monkeypatch.delenv(env_name("TEMPLATES_DIR"), raising=False)


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "Project"
    (root / META_DIR).mkdir(parents=True)
    (root / META_DIR / "Project.md").write_text("# SEITON Project\n")
    (root / META_DIR / "Templates.md").write_text("# Templates\nStandard\n")
    for folder in ("finanz", "info", "work"):
        (root / META_DIR / "Templates" / "Standard" / folder).mkdir(parents=True)
        (root / folder).mkdir()
    (root / META_DIR / "ACLs.md").write_text(ACLS)
    (root / "finanz" / "Bilanz.md").write_text("# Bilanz\n")
    return root


def test_beside_its_source_there_is_nothing_to_say(project):
    assert rights_note(project / "finanz" / "Bilanz.md", project / "finanz" / "Bilanz.pdf") is None


def test_where_more_people_read_it_names_them_and_the_sources_readers(project):
    note = rights_note(project / "finanz" / "Bilanz.md", project / "work" / "Bilanz.pdf")
    assert note.more == ["Mia"]
    assert {"Admin", "Buchhalter"} <= set(note.groups) and "Entwickler" not in note.groups


def test_outside_the_rights_anyone_who_gets_it_reads_it(project, tmp_path):
    outside = tmp_path / "Downloads"
    outside.mkdir()
    note = rights_note(project / "finanz" / "Bilanz.md", outside / "Bilanz.pdf")
    assert note.outside and note.more == []


def test_a_source_everyone_reads_needs_no_note_anywhere(project, tmp_path):
    (project / "info" / "Willkommen.md").write_text("x")
    (project / "Readme.md").write_text("x")
    # /info is read by Anna (Admin) and Karl, Mia (Alle): all three
    assert rights_note(project / "info" / "Willkommen.md", tmp_path / "Willkommen.pdf") is None


def test_without_rules_there_is_nothing_to_say(tmp_path):
    (tmp_path / "a.md").write_text("x")
    assert rights_note(tmp_path / "a.md", tmp_path / "b" / "a.pdf") is None


def test_the_note_in_words(project, tmp_path):
    inside = rights_note_text(project / "finanz" / "Bilanz.md", project / "work" / "Bilanz.pdf")
    assert "Bilanz.pdf" in inside and "Admin" in inside and "Buchhalter" in inside and "Mia" in inside
    outside = rights_note_text(project / "finanz" / "Bilanz.md", tmp_path / "Bilanz.pdf")
    assert "outside" in outside
    assert rights_note_text(project / "finanz" / "Bilanz.md", project / "finanz" / "Bilanz.pdf") is None
