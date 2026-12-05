"""The window's place and size, kept in the note's front matter, are no change of the user's:
saved quietly where the note can be written, left out where it cannot. Only reading a note
gives no notices, no copy beside it and no question on closing ("docs/Prüfung 2026-11-18.md",
re-check 2026-11-20: a note one may only read gave all three)."""

import time

import pytest
from PySide6.QtWidgets import QApplication

from core.brand import META_DIR, env_name
from examples.PostFix.main import PostFixWindow

ACLS = ("# Permissions\n\n## Admin\n- /*: *\n\n## Team\n- /Lesen/: read\n\n# Users\nAnna: Admin\nKarl: Team\n")
TEXT = "# Titel\n\nText.\n"


def _wait(seconds=0.6):
    app = QApplication.instance()
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


@pytest.fixture
def window():
    made, notes, asked = [], [], []

    def make(path):
        w = PostFixWindow(open_path=path, ui_language="en")
        w._notify = lambda text: notes.append(text)
        w._may_close_unsaved = lambda: asked.append(True) or True
        w.show()
        made.append(w)
        return w

    make.notes, make.asked = notes, asked
    yield make
    for w in made:
        w._has_local_changes = False
        w.close()
    _wait(0.1)


def _look_and_close(window, note):
    w = window(note)
    _wait()
    w.resize(700, 500)
    w.move(40, 40)
    _wait()
    w.close()
    _wait(0.2)


def _notes_in(folder):
    return sorted(str(p.relative_to(folder)) for p in folder.rglob("*.md"))


def test_the_window_place_of_a_writable_note_is_saved(tmp_path, window):
    note = tmp_path / "Notiz.md"
    note.write_text(TEXT)
    _look_and_close(window, note)
    after = note.read_text()
    assert "window_width_px: 700" in after and after.endswith(TEXT)
    assert not window.notes and not window.asked


def test_a_write_protected_note_is_read_without_notices(tmp_path, window):
    note = tmp_path / "Nur lesen.md"
    note.write_text(TEXT)
    note.chmod(0o444)
    try:
        _look_and_close(window, note)
    finally:
        note.chmod(0o644)
    assert note.read_text() == TEXT
    assert _notes_in(tmp_path) == ["Nur lesen.md"]  # no copy beside it
    assert not window.notes and not window.asked


def test_a_note_in_a_write_protected_folder_asks_nothing_on_closing(tmp_path, window):
    folder = tmp_path / "Freigabe"
    folder.mkdir()
    note = folder / "Nur lesen.md"
    note.write_text(TEXT)
    note.chmod(0o444)
    folder.chmod(0o555)
    try:
        _look_and_close(window, note)
    finally:
        folder.chmod(0o755)
        note.chmod(0o644)
    assert not window.notes and not window.asked


def test_a_reader_under_enforcement_reads_without_notices(tmp_path, window, monkeypatch):
    root = tmp_path / "Firma"
    (root / META_DIR).mkdir(parents=True)
    (root / META_DIR / "Project.md").write_text("# Project\n")
    (root / META_DIR / "ACLs.md").write_text(ACLS)
    (root / "Lesen").mkdir()
    note = root / "Lesen" / "Info.md"
    note.write_text(TEXT)
    monkeypatch.setenv(env_name("ACL_MODE"), "enforce")
    monkeypatch.setenv(env_name("ACL_USER"), "karl")
    _look_and_close(window, note)
    assert note.read_text() == TEXT
    assert _notes_in(root / "Lesen") == ["Info.md"]
    assert not window.notes and not window.asked


def test_a_note_moved_away_while_only_read_leaves_no_copy(tmp_path, window):
    note = tmp_path / "Ablage.md"
    note.write_text(TEXT)
    w = window(note)
    _wait()
    (tmp_path / "2026").mkdir()
    note.rename(tmp_path / "2026" / "Ablage.md")
    _wait(0.4)
    w.move(60, 60)
    _wait()
    w.close()
    _wait(0.2)
    assert _notes_in(tmp_path) == ["2026/Ablage.md"]
    assert not window.notes and not window.asked


def test_what_is_typed_into_a_write_protected_note_is_still_kept(tmp_path, window):
    # The other side: typed text is never dropped quietly (PF3/X2).
    note = tmp_path / "Nur lesen.md"
    note.write_text(TEXT)
    note.chmod(0o444)
    try:
        w = window(note)
        _wait()
        w.editor.set_body(TEXT + "Getippt.\n")
        w._on_editor_text_changed()
        _wait()
        w.close()
        _wait(0.2)
    finally:
        note.chmod(0o644)
    assert note.read_text() == TEXT
    assert "Getippt." in (tmp_path / "Nur lesen (Konflikt).md").read_text()
    assert window.notes


def test_a_front_matter_that_is_no_yaml_is_left_as_it_is(tmp_path, window):
    # "title: Notiz: Wichtig" is no YAML; a second block with the window values went before it.
    note = tmp_path / "Kaputt.md"
    text = "---\ntitle: Notiz: Wichtig\ntags: [a, b]\n---\n# Titel\n\nText.\n"
    note.write_text(text)
    _look_and_close(window, note)
    assert note.read_text() == text
    assert not window.asked
    assert any("no valid YAML" in text for text in window.notes)  # said, as nothing is kept there
