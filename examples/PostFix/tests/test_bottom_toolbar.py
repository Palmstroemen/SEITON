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


def test_without_pandoc_print_and_obsidian(toolbar):
    # no Pandoc: printing the editor's way, and Obsidian; nothing to turn into
    assert [b._flyout_label for b in toolbar._primary_buttons] == ["print", "text"]
    assert _offered(toolbar, "text") == ["Obsidian"]
    assert _offered(toolbar, "print") == ["PDF"]  # no printer set up: no placeholder printer


def test_the_path_reaches_obsidian_encoded():
    from examples.PostFix.main import obsidian_uri

    assert obsidian_uri("/home/a/Notizen & Ideen/#1.md") == \
        "obsidian://open?path=%2Fhome%2Fa%2FNotizen%20%26%20Ideen%2F%231.md"


# --- Print, Edit further as, Turn into (core/render.py OFFER_GROUPS, decided 2026-12-10) ---------

ALL = ["pdf", "docx", "odt", "html", "slides", "pptx", "odp"]


@pytest.fixture
def making(toolbar):
    toolbar.set_offers_provider(lambda: ALL)
    return toolbar


def _button(bar, key):
    return next(b for b in bar._primary_buttons if b._flyout_label == key)


def _tiles(bar, key):
    from PySide6.QtWidgets import QPushButton
    bar.show_flyout(key, _button(bar, key))
    return [bar.flyout_layout.itemAt(i).widget().findChild(QPushButton) for i in range(bar.flyout_layout.count())]


def test_three_buttons_print_edit_further_turn_into(making):
    assert [b._flyout_label for b in making._primary_buttons] == ["print", "text", "transform"]
    assert [_button(making, k).toolTip() for k in ("print", "text", "transform")] == \
        ["Print", "Edit further as", "Turn into"]
    assert _offered(making, "print") == ["PDF"]
    assert _offered(making, "text") == ["Obsidian", "Word document", "LibreOffice text"]
    assert _offered(making, "transform") == ["Web page", "Slides", "PowerPoint", "LibreOffice presentation"]


def test_the_printers_stand_beside_the_pdf(making):
    making._printers = [{"name": "Brother_HL", "label": "Büro"}]
    assert _offered(making, "print") == ["PDF", "Büro"]
    printed = []
    making.printRequested.connect(printed.append)
    _tiles(making, "print")[1].click()
    assert printed == ["Brother_HL"]


def test_the_pdf_is_pandocs_where_there_is_pandoc(making):
    asked, printed = [], []
    making.makeRequested.connect(asked.append)
    making.printRequested.connect(printed.append)
    _tiles(making, "print")[0].click()
    assert asked == ["pdf"] and printed == []


def test_without_pandoc_the_pdf_is_the_editors(toolbar):
    printed = []
    toolbar.printRequested.connect(printed.append)
    _tiles(toolbar, "print")[0].click()
    assert printed == ["PDF"]


def test_obsidian_opens_the_note_the_others_make_a_copy(making):
    opened, asked = [], []
    making.openInRequested.connect(opened.append)
    making.makeRequested.connect(asked.append)
    tiles = _tiles(making, "text")
    tiles[0].click()
    tiles[2].click()
    assert opened == ["Obsidian"] and asked == ["odt"]


def test_only_what_fits_the_note_now(toolbar):
    toolbar.set_offers_provider(lambda: ["pdf", "docx", "odt", "html"])
    assert [b._flyout_label for b in toolbar._primary_buttons] == ["print", "text", "transform"]
    assert _offered(toolbar, "transform") == ["Web page"]  # no slides yet: a short note


def test_a_tile_asks_for_its_format(making):
    asked = []
    making.makeRequested.connect(asked.append)
    _tiles(making, "transform")[1].click()
    assert asked == ["slides"]


def test_while_it_is_made_its_button_turns_and_says_so(making):
    turn, text = _button(making, "transform"), _button(making, "text")
    idle, text_idle = turn.text(), text.text()
    making.set_making("Vortrag.odp is being made – one moment", "odp")
    assert turn.toolTip() == "Vortrag.odp is being made – one moment"
    first = turn.text()
    making._spin()
    assert turn.text() != first and turn.text() != idle  # it turns
    assert text.text() == text_idle  # the others rest
    making.set_making("")
    assert turn.text() == idle and turn.toolTip() == "Turn into"


@pytest.mark.parametrize("fmt, key, label", [("pdf", "print", "Print"), ("docx", "text", "Edit further as")])
def test_each_format_turns_its_own_button(making, fmt, key, label):
    making.set_making("x is being made – one moment", fmt)
    assert _button(making, key).toolTip() == "x is being made – one moment"
    making.set_making("")
    assert _button(making, key).toolTip() == label


def test_the_book_is_edited_further_web_page_and_mails_are_turned_into(toolbar):
    # 2026-12-23: worked on further (Word, the book) apart from taken much as it is
    toolbar.set_offers_provider(lambda: ["pdf", "docx", "odt", "html", "epub", "email", "email_pdf"])
    assert _offered(toolbar, "text") == ["Obsidian", "Word document", "LibreOffice text", "E-book (EPUB)"]
    assert _offered(toolbar, "transform") == ["Web page", "E-mail", "E-mail with PDF"]
    asked = []
    toolbar.makeRequested.connect(asked.append)
    _tiles(toolbar, "transform")[-1].click()
    assert asked == ["email_pdf"]
    toolbar.set_making("Umzug.md goes into a new mail – one moment", "email_pdf")
    assert toolbar._making_key == "transform"  # its button turns
