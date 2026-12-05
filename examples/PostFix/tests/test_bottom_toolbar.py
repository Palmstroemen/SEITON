"""The bottom toolbar offers only what is wired ("docs/Prüfung 2026-11-18.md", PF14): no "Send
to" (every target opened the note in its default program), "Open in" only Obsidian, and printing
only to PDF and real printers. The note's path reaches Obsidian encoded."""

import os

import pytest
from PySide6.QtWidgets import QApplication, QLabel

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def toolbar(monkeypatch):
    QApplication.instance() or QApplication([])
    from examples.PostFix.ui_panels import BottomToolbar

    bar = BottomToolbar()
    bar._desktop_index, bar._printers, bar._runtime_resources_loaded = {}, [], True  # no lpstat
    yield bar
    bar.deleteLater()


def _offered(bar, action):
    button = next(b for b in bar._primary_buttons if b._flyout_label == action)
    bar.show_flyout(action, button)
    labels = []
    for i in range(bar.flyout_layout.count()):
        widget = bar.flyout_layout.itemAt(i).widget()
        labels += [label.text() for label in widget.findChildren(QLabel) if label.text()]
    return labels


def test_only_wired_targets_are_offered(toolbar):
    assert [b._flyout_label for b in toolbar._primary_buttons] == ["open_in", "print"]
    assert _offered(toolbar, "open_in") == ["Obsidian"]
    assert _offered(toolbar, "print") == ["PDF"]  # no printer set up: no placeholder printer


def test_the_path_reaches_obsidian_encoded():
    from examples.PostFix.main import obsidian_uri

    assert obsidian_uri("/home/a/Notizen & Ideen/#1.md") == \
        "obsidian://open?path=%2Fhome%2Fa%2FNotizen%20%26%20Ideen%2F%231.md"


# --- "Make into": the note as PDF, Word, slides (core/render.py) -----------------------------

@pytest.fixture
def making(toolbar):
    toolbar.set_offers_provider(lambda: ["pdf", "docx", "html"])
    return toolbar


def test_make_into_offers_what_fits_the_note(making):
    assert [b._flyout_label for b in making._primary_buttons] == ["open_in", "print", "make"]
    assert _offered(making, "make") == ["PDF", "Word document", "Web page"]


def test_a_tile_asks_for_its_format(making):
    asked = []
    making.makeRequested.connect(asked.append)
    button = next(b for b in making._primary_buttons if b._flyout_label == "make")
    making.show_flyout("make", button)
    from PySide6.QtWidgets import QPushButton
    tiles = [making.flyout_layout.itemAt(i).widget().findChild(QPushButton) for i in range(making.flyout_layout.count())]
    tiles[1].click()
    assert asked == ["docx"]


def test_while_it_is_made_the_button_turns_and_says_so(making):
    button = next(b for b in making._primary_buttons if b._flyout_label == "make")
    idle = button.text()
    making.set_making("Umzug.pdf is being made – one moment")
    assert button.toolTip() == "Umzug.pdf is being made – one moment"
    first = button.text()
    making._spin()
    assert button.text() != first and button.text() != idle  # it turns
    making.set_making("")
    assert button.text() == idle and button.toolTip() == "Make into"


def test_without_pandoc_there_is_no_make_button(toolbar):
    toolbar.set_offers_provider(None)
    assert "make" not in [b._flyout_label for b in toolbar._primary_buttons]
