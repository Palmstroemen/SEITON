"""The one editor of a PostFix (examples/PostFix/editor_host.py): CodeMirror in QtWebEngine, moved into
the note being edited; every note keeps its own text, cursor and undo history in it. Runs a real
browser page without a screen."""

import json
import os
import time
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QWidget

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def page(app):
    # One page for all tests, as for all notes of a PostFix: pages made and deleted one after
    # another crash QtWebEngine now and then.
    from examples.PostFix.editor_host import EditorHost

    editor = EditorHost()
    assert _wait(app, lambda: editor.ready, 20), "the editor page did not load"
    yield editor
    editor.shutdown()


@pytest.fixture
def host(app, page):
    yield page
    if page.owner() is not None:
        page.release(page.owner())
    for note in ("a.md", "b.md"):
        page.drop(note)  # the next test starts with notes new to the editor
    _wait(app, lambda: False, 0.1)


def _wait(app, condition, seconds=5):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return False


def _js(app, host, code):
    result = {}
    host.view.page().runJavaScript(code, 0, lambda value: result.update(value=value))
    _wait(app, lambda: "value" in result)
    return result.get("value")


def _type(app, host, text):
    # As a keystroke would: an input transaction at the cursor.
    _js(app, host, f"(h => h.view.dispatch(h.view.state.replaceSelection({text!r}), {{userEvent: 'input'}}))(window.host)")
    _wait(app, lambda: False, 0.1)


def test_typed_text_reaches_python_with_its_note(app, host, tmp_path):
    changes = []
    host.changed.connect(lambda note, text: changes.append((note, text)))
    a = QWidget()
    host.attach(a, "a.md", "Hallo", tmp_path)
    _wait(app, lambda: False, 0.2)
    _type(app, host, "X")
    assert _wait(app, lambda: changes)
    assert changes[-1] == ("a.md", "HalloX")  # a note new to the editor: the cursor at its end


def test_each_note_keeps_its_own_undo(app, host, tmp_path):
    a, b = QWidget(), QWidget()
    host.attach(a, "a.md", "Erste", tmp_path)
    _wait(app, lambda: False, 0.2)
    _type(app, host, "A")
    host.attach(b, "b.md", "Zweite", tmp_path)
    _wait(app, lambda: False, 0.2)
    _type(app, host, "B")
    host.attach(a, "a.md", "ErsteA", tmp_path)
    _wait(app, lambda: False, 0.2)
    _js(app, host, "PostFixEditor.undoOnce(window.host)")
    assert _js(app, host, "window.host.getDoc('a.md')") == "Erste"
    assert _js(app, host, "window.host.getDoc('b.md')") == "ZweiteB"  # untouched by a's undo


def test_a_change_from_outside_is_not_reported_back_as_typing(app, host, tmp_path):
    changes = []
    host.changed.connect(lambda note, text: changes.append(note))
    host.attach(QWidget(), "a.md", "Alt", tmp_path)
    _wait(app, lambda: False, 0.2)
    host.set_doc("a.md", "Neu von außen")
    _wait(app, lambda: False, 0.3)
    assert _js(app, host, "window.host.getDoc('a.md')") == "Neu von außen" and changes == []


def test_the_editor_moves_between_notes_and_outlives_a_closed_one(app, host, tmp_path):
    a, b = QWidget(), QWidget()
    left = []
    host.attach(a, "a.md", "A", tmp_path, on_leave=lambda: left.append("a"))
    assert host.view.parent() is a
    host.attach(b, "b.md", "B", tmp_path)
    assert host.view.parent() is b and left == ["a"]
    host.release(b)  # the note's window closes
    b.deleteLater()
    _wait(app, lambda: False, 0.3)
    assert host.view.parent() is None and _js(app, host, "1 + 1") == 2  # the editor lives on


def test_a_link_reports_its_note(app, host, tmp_path):
    links = []
    host.linkClicked.connect(lambda note, href: links.append((note, href)))
    host.attach(QWidget(), "a.md", "Text\n\n[weiter](<../Lektion02/Markdown-Dateien.md>)\n\nEnde", tmp_path)  # cursor away from it
    _wait(app, lambda: False, 0.3)
    _js(app, host, "window.host.view.contentDOM.querySelector('.cm-md-link')"
                   ".dispatchEvent(new MouseEvent('mousedown', {bubbles: true}))")
    assert _wait(app, lambda: links)
    assert links == [("a.md", "../Lektion02/Markdown-Dateien.md")]


def test_a_note_deleted_with_the_editor_in_it_does_not_take_the_editor_along(app, host, tmp_path):
    note = QWidget()
    host.attach(note, "a.md", "A", tmp_path)
    note.deleteLater()  # gone without closing first
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)  # processEvents() leaves deletions
    assert host.owner() is None and host.view.parent() is None
    assert _js(app, host, "window.host.getDoc('a.md')") == "A"  # the editor and its states live on


def test_pictures_have_square_corners_and_one_alone_on_its_line_sits_in_the_middle(app, host, tmp_path):
    # As in the light view: the picture as it is, a line of its own centres it.
    host.attach(QWidget(), "a.md", "Text\n\n![Box|20](box.png)\n\nEin Bild ![x|20](x.png) im Text\n\nEnde", tmp_path)
    _wait(app, lambda: False, 0.3)
    styles = _js(app, host, "JSON.stringify([...window.host.view.contentDOM.querySelectorAll('.cm-md-image')].map(i => "
                            "[getComputedStyle(i).borderTopLeftRadius, getComputedStyle(i.closest('.cm-line')).textAlign]))")
    assert json.loads(styles) == [["0px", "center"], ["0px", "start"]]  # nested lists come back as JSON


def test_the_shade_while_the_editor_loads_shows_a_turning_spinner(app):
    # As Scope shows something being made: a spinner in the middle of the note, turning, and
    # gone with the shade (the wait pointer beside the cursor alone was easy to miss).
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QColor
    from examples.PostFix import editor_host

    note = QWidget()
    note.resize(400, 300)
    note.setStyleSheet("background: #fff8b0")
    note.show()
    try:
        editor_host.dim(note, QRect(0, 0, 400, 300))
        shade = editor_host._dim
        first = shade.angle()
        _wait(app, lambda: False, 0.3)
        assert shade.angle() != first  # it turns
        image = shade.grab().toImage()
        middle = {image.pixelColor(x, y).lightness() for x in range(170, 231) for y in range(120, 181)}
        corner = {image.pixelColor(x, y).lightness() for x in range(0, 30) for y in range(0, 30)}
        assert len(corner) == 1 and min(middle) < min(corner) - 60  # drawn in the middle only
        editor_host.undim()
        assert editor_host._dim is None and not shade.isVisible()
    finally:
        editor_host.undim()
        note.close()


def test_a_renamed_note_keeps_its_cursor_and_undo(app, host, tmp_path):
    """A note renamed (PostFix names a new note by its heading) is the same note to the editor:
    the cursor stays where one types - never thrown to the end, out of the heading."""
    changes = []
    host.changed.connect(lambda note, text: changes.append((note, text)))
    a = QWidget()
    host.attach(a, "a.md", "# Ti\n\nText", tmp_path)
    _wait(app, lambda: False, 0.2)
    _js(app, host, "(h => h.view.dispatch({selection: {anchor: 4}}))(window.host)")  # after "# Ti"
    _type(app, host, "tel")
    host.rename("a.md", "b.md")
    _wait(app, lambda: False, 0.2)
    _type(app, host, "X")
    assert _wait(app, lambda: changes and changes[-1][0] == "b.md")
    assert changes[-1] == ("b.md", "# TitelX\n\nText")
    _js(app, host, "PostFixEditor.undoOnce(window.host)")
    assert _js(app, host, "window.host.getDoc('b.md')") == "# Titel\n\nText"
    assert _js(app, host, "window.host.getDoc('a.md') === null") is True  # the old name is gone
    host.drop("b.md")
