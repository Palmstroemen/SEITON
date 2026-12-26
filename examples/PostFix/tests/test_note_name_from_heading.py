"""A new note takes its name from its first heading: Scope makes "Neue Notiz.md" with "# Neue
Notiz", and what the heading becomes is the file's name - when the heading is done: Return at
its end, or the next change outside it (never a pause alone, never with every letter), or the
note left; and as long as the note is new in its window. A note named before (by its heading or
in the name field, or opened again later) keeps its name whatever its heading says.

The other way round stays as it was: a name typed into the name field becomes the heading."""

import time

import pytest
from PySide6.QtWidgets import QApplication

from examples.PostFix.main import PostFixWindow


def _wait(seconds=0.3):
    app = QApplication.instance()
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


@pytest.fixture
def window():
    made, notes = [], []

    def make(path):
        w = PostFixWindow(open_path=path, ui_language="en")
        w._notify = lambda text: notes.append(text)
        w.show()
        made.append(w)
        _wait(0.2)
        return w

    make.notes = notes
    yield make
    for w in made:
        w.close()
    _wait(0.1)


def _new_note(folder, name="Neue Notiz"):
    note = folder / f"{name}.md"
    note.write_text(f"# {name}\n\n", encoding="utf-8")
    return note


def _type(w, body):
    w.editor.set_body(body)
    w._on_editor_text_changed()


def _names(folder):
    return sorted(p.name for p in folder.glob("*.md"))


def test_a_pause_in_the_heading_names_nothing(tmp_path, window):
    # The heading is typed until Return: a pause to think ends nothing.
    w = window(_new_note(tmp_path))
    _type(w, "# Urlaub\n\n")
    _wait(1.5)
    assert _names(tmp_path) == ["Neue Notiz.md"]


def test_return_after_the_heading_names_the_note(tmp_path, window):
    w = window(_new_note(tmp_path))
    _type(w, "# Urlaub 2026\n\n")
    assert _names(tmp_path) == ["Neue Notiz.md"]  # not with every letter
    _type(w, "# Urlaub 2026\n\n\n")  # Return at its end: the heading as it is, the text grows
    assert _names(tmp_path) == ["Urlaub 2026.md"]
    assert w.editor.current_path == tmp_path / "Urlaub 2026.md"
    assert w.file_name_edit.text() == "Urlaub 2026"
    _type(w, "# Urlaub 2026\n\nPacken.\n")
    w.close()
    _wait(0.2)
    assert (tmp_path / "Urlaub 2026.md").read_text(encoding="utf-8").endswith("# Urlaub 2026\n\nPacken.\n")


def test_while_new_in_its_window_the_name_follows_the_heading(tmp_path, window):
    # Back in the heading and done again: the name follows, as long as the note is new here.
    w = window(_new_note(tmp_path))
    _type(w, "# Urlaub\n\n")
    _type(w, "# Urlaub\n\nText")
    _type(w, "# Urlaub 2026\n\nText")
    _type(w, "# Urlaub 2026\n\nText.")
    assert _names(tmp_path) == ["Urlaub 2026.md"]


def test_closing_right_after_typing_still_names_the_note(tmp_path, window):
    w = window(_new_note(tmp_path, "New Note 2"))
    _type(w, "# Einkauf\n\nBrot\n")
    w.close()
    _wait(0.2)
    assert _names(tmp_path) == ["Einkauf.md"]
    assert "Brot" in (tmp_path / "Einkauf.md").read_text(encoding="utf-8")


def test_opened_again_later_the_note_keeps_its_name(tmp_path, window):
    w = window(_new_note(tmp_path))
    _type(w, "# Urlaub\n\n")
    w.close()
    _wait(0.2)
    again = window(tmp_path / "Urlaub.md")
    _type(again, "# Urlaub in Kreta\n\n")
    again._name_from_heading()
    assert _names(tmp_path) == ["Urlaub.md"]


def test_a_note_that_is_not_new_keeps_its_name(tmp_path, window):
    note = tmp_path / "Protokoll.md"
    note.write_text("# Protokoll\n\nText\n", encoding="utf-8")
    w = window(note)
    _type(w, "# Protokoll vom Montag\n\nText\n")
    w._name_from_heading()
    assert _names(tmp_path) == ["Protokoll.md"]


def test_a_new_note_whose_heading_was_already_changed_is_not_renamed(tmp_path, window):
    # "Neue Notiz.md" whose heading says something else (written by hand, older): not new.
    note = tmp_path / "Neue Notiz.md"
    note.write_text("# Ideen\n\n", encoding="utf-8")
    w = window(note)
    _type(w, "# Ideen für 2027\n\n")
    w._name_from_heading()
    assert _names(tmp_path) == ["Neue Notiz.md"]


def test_a_name_already_taken_is_said_and_another_heading_still_names_it(tmp_path, window):
    (tmp_path / "Urlaub.md").write_text("# Urlaub\n\nalt\n", encoding="utf-8")
    w = window(_new_note(tmp_path))
    _type(w, "# Urlaub\n\n")
    w._name_from_heading()
    w._name_from_heading()  # said once, not at every pause
    assert _names(tmp_path) == ["Neue Notiz.md", "Urlaub.md"]
    assert (tmp_path / "Urlaub.md").read_text(encoding="utf-8") == "# Urlaub\n\nalt\n"
    assert len([n for n in window.notes if "Urlaub" in n]) == 1
    _type(w, "# Urlaub 2\n\n")
    w._name_from_heading()
    assert _names(tmp_path) == ["Urlaub 2.md", "Urlaub.md"]


def test_a_slash_in_the_heading_becomes_a_dash_in_the_name(tmp_path, window):
    w = window(_new_note(tmp_path))
    _type(w, "# Ein/Aus\n\n")
    w._name_from_heading()
    assert _names(tmp_path) == ["Ein-Aus.md"]


def test_an_empty_heading_or_none_leaves_the_name(tmp_path, window):
    w = window(_new_note(tmp_path))
    for body in ("# \n\nText\n", "Text ohne Überschrift\n", "```\n# im Code\n```\n"):
        _type(w, body)
        w._name_from_heading()
    assert _names(tmp_path) == ["Neue Notiz.md"]


def test_the_name_field_names_the_note_and_sets_its_heading(tmp_path, window):
    # The existing way, without a test until now; and after it the heading no longer renames.
    w = window(_new_note(tmp_path))
    w.file_name_edit.setText("Rezepte")
    w.on_filename_edit_finished()
    assert _names(tmp_path) == ["Rezepte.md"]
    assert w.editor.body().startswith("# Rezepte")
    _type(w, "# Rezepte von Oma\n\n")
    w._name_from_heading()
    assert _names(tmp_path) == ["Rezepte.md"]


# Renamed elsewhere (Scope) while open: the window follows the file under its new name -
# never the old name written back, and no heading names it again.

def test_a_note_renamed_elsewhere_is_followed_under_its_new_name(tmp_path, window):
    note = tmp_path / "Fragen.md"
    note.write_text("# Fragen\n\nWas?\n", encoding="utf-8")
    w = window(note)
    note.rename(tmp_path / "Fragen an Fritz.md")
    _wait(1.0)
    assert w.editor.current_path == tmp_path / "Fragen an Fritz.md"
    _type(w, "# Fragen\n\nWas? Mehr.\n")
    assert w._save_current_document()
    assert _names(tmp_path) == ["Fragen an Fritz.md"]
    assert "Mehr." in (tmp_path / "Fragen an Fritz.md").read_text(encoding="utf-8")


def test_a_new_note_renamed_elsewhere_keeps_that_name_when_closed(tmp_path, window):
    w = window(_new_note(tmp_path))
    _type(w, "# Neue Notiz\n\nText.\n")
    (tmp_path / "Neue Notiz.md").rename(tmp_path / "Fragen an Fritz.md")
    _wait(1.0)
    _type(w, "# Neue Notiz\n\nText. Mehr.\n")
    w.close()
    _wait(0.2)
    assert _names(tmp_path) == ["Fragen an Fritz.md"]
    assert "Mehr." in (tmp_path / "Fragen an Fritz.md").read_text(encoding="utf-8")


def test_a_note_deleted_elsewhere_is_still_kept_beside(tmp_path, window):
    note = tmp_path / "Weg.md"
    note.write_text("# Weg\n", encoding="utf-8")
    w = window(note)
    note.unlink()
    (tmp_path / "Anders.md").write_text("# Anders\n", encoding="utf-8")
    _wait(1.0)
    _type(w, "# Weg\n\nNoch da.\n")
    w._save_current_document()
    assert w.editor.current_path != tmp_path / "Anders.md"
    assert "Noch da." not in (tmp_path / "Anders.md").read_text(encoding="utf-8")
