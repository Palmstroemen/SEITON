"""render in Scope (docs/Designdokument.md, "One Markdown source, many formats"): a built file says
"← Bericht.md" behind its name, a Markdown file's context menu offers the formats that fit it,
the note about rights comes before building, and building runs in the background."""

import os
from pathlib import Path

import pytest
from PySide6.QtCore import QPointF, Qt, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest

from core.brand import env_name

SCOPE_DIR = Path(__file__).resolve().parents[1]


def _walk(item):
    yield item
    for child in item.childItems():
        yield from _walk(child)


def _variant(value):
    return value.toVariant() if hasattr(value, "toVariant") else value


def _entry(view, label):
    return next(i for i in _walk(view.rootObject()) if i.property("label") == label and i.property("itemPath") is not None)


def _in(view, name, root=None):
    return [i for i in _walk(root or view.contentItem()) if i.objectName() == name]


def _named(view, name):
    return next((i for i in _walk(view.rootObject()) if i.objectName() == name), None)


def _make_into(view, title="Edit further as"):
    """A submenu's entry in the open context menu ("Print", "Edit further as", "Turn into")."""
    return next(i for i in _walk(view.contentItem())
                if i.property("text") == title and "MenuItem" in i.metaObject().className())


def _click(view, item, button=Qt.LeftButton):
    centre = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
    QTest.mouseClick(view, button, Qt.NoModifier, centre)
    QTest.qWait(120)


@pytest.fixture
def panel(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QGuiApplication.instance() or QGuiApplication([])
    qml = tmp_path / "host.qml"
    qml.write_text(
        f'import QtQuick 2.15\nimport "{SCOPE_DIR.as_uri()}"\n'
        'Item { width: 1000; height: 640\n'
        '  property var asked: []\n'
        '  property var printed: []\n'
        '  ListModel { id: files\n'
        '    ListElement { name: "Bericht.md"; isDir: false; isEmbryo: false; isVirtual: false; path: "/x/Bericht.md";'
        ' builtFrom: ""; builtSource: ""; builtFormat: ""; builtStale: false; builtLost: false; renderPending: false }\n'
        '    ListElement { name: "Bericht.pdf"; isDir: false; isEmbryo: false; isVirtual: false; path: "/x/Bericht.pdf";'
        ' builtFrom: "Bericht.md"; builtSource: "/x/Bericht.md"; builtFormat: "pdf"; builtStale: false; builtLost: false; renderPending: false }\n'
        '    ListElement { name: "Folien.slides.html"; isDir: false; isEmbryo: false; isVirtual: false; path: "/x/Folien.slides.html";'
        ' builtFrom: "Folien.md"; builtSource: "/x/Folien.md"; builtFormat: "slides"; builtStale: true; builtLost: false; renderPending: false }\n'
        '    ListElement { name: "Bild.png"; isDir: false; isEmbryo: false; isVirtual: false; path: "/x/Bild.png";'
        ' builtFrom: ""; builtSource: ""; builtFormat: ""; builtStale: false; builtLost: false; renderPending: false }\n'
        '    ListElement { name: "Umzug.pdf"; isDir: false; isEmbryo: false; isVirtual: false; path: "/x/Umzug.pdf";'
        ' builtFrom: ""; builtSource: ""; builtFormat: ""; builtStale: false; builtLost: false; renderPending: true }\n'
        '  }\n'
        '  FilesPanel { objectName: "panel"; anchors.fill: parent; itemsModel: files; showFolders: true\n'
        '    currentPath: "/x"\n'
        '    renderGroups: ({ "print": ["pdf"], "text": ["docx", "odt", "epub"], "transform": ["html", "email", "email_pdf", "slides", "pptx", "odp"] })\n'
        '    printers: [{ "name": "Brother_HL", "label": "Büro" }]\n'
        '    onPrintRequested: function(path, printer) { parent.printed = parent.printed.concat([path + " " + printer]) }\n'
        '    renderOffersFor: function(path) { return path === "/x/Bericht.md" ? ["pdf", "docx", "odt", "html", "epub", "email", "email_pdf", "odp"] : [] }\n'
        '    onRenderRequested: function(path, fmt) { parent.asked = parent.asked.concat([path + " " + fmt]) } }\n'
        '}\n', encoding="utf-8")
    view = QQuickView()
    view.setSource(QUrl.fromLocalFile(str(qml)))
    assert view.status() == QQuickView.Ready, [e.toString() for e in view.errors()]
    view.show()
    QTest.qWait(150)
    yield view
    view.close()


def test_a_built_file_says_where_it_comes_from(panel):
    assert _entry(panel, "Bericht.pdf").property("nameNote") == "← Bericht.md"
    assert _entry(panel, "Folien.slides.html").property("nameNote") == "← Folien.md, out of date"
    assert _entry(panel, "Bericht.md").property("nameNote") == ""


def test_a_built_file_is_not_pale(panel):
    assert _entry(panel, "Bericht.pdf").opacity() == 1.0


def test_the_note_is_shown_behind_the_name(panel):
    _named(panel, "panel").setProperty("itemStyle", "smallIcon")  # the list: names in a row
    QTest.qWait(100)
    notes = [i for i in _in(panel, "nameNoteLabel", panel.rootObject()) if i.isVisible()]
    assert sorted(n.property("text") for n in notes) == ["being made – please wait", "← Bericht.md",
                                                         "← Folien.md, out of date"]


def test_a_markdown_file_offers_what_fits(panel):
    _click(panel, _entry(panel, "Bericht.md"), Qt.RightButton)
    _click(panel, _make_into(panel))
    items = [i for i in _in(panel, "renderTextItem") if i.isVisible()]
    assert [i.property("text") for i in items] == ["Word document", "LibreOffice text", "E-book (EPUB)"]
    _click(panel, items[1])
    assert _variant(panel.rootObject().property("asked")) == ["/x/Bericht.md odt"]


def test_turning_into_has_its_own_submenu(panel):
    _click(panel, _entry(panel, "Bericht.md"), Qt.RightButton)
    _click(panel, _make_into(panel, "Turn into"))
    items = [i for i in _in(panel, "renderTransformItem") if i.isVisible()]
    assert [i.property("text") for i in items] == ["Web page", "E-mail", "E-mail with PDF",
                                                   "LibreOffice presentation"]
    _click(panel, items[-1])
    assert _variant(panel.rootObject().property("asked")) == ["/x/Bericht.md odp"]


def test_print_offers_the_pdf_and_the_printers(panel):
    _click(panel, _entry(panel, "Bericht.md"), Qt.RightButton)
    _click(panel, _make_into(panel, "Print"))
    items = [i for i in _in(panel, "renderPrintItem") if i.isVisible()]
    assert [i.property("text") for i in items] == ["PDF", "Büro"]
    _click(panel, items[1])
    assert _variant(panel.rootObject().property("printed")) == ["/x/Bericht.md Brother_HL"]
    assert _variant(panel.rootObject().property("asked")) == []


def test_other_files_offer_nothing(panel):
    _click(panel, _entry(panel, "Bild.png"), Qt.RightButton)
    for title in ("Print", "Edit further as", "Turn into"):
        assert not _make_into(panel, title).isEnabled(), title


def test_an_out_of_date_file_is_made_again_from_its_source(panel):
    _click(panel, _entry(panel, "Folien.slides.html"), Qt.RightButton)
    again = _in(panel, "renderAgainItem")[0]
    assert again.isEnabled()
    _click(panel, again)
    assert _variant(panel.rootObject().property("asked")) == ["/x/Folien.md slides"]


def test_an_up_to_date_file_is_not_offered_again(panel):
    _click(panel, _entry(panel, "Bericht.pdf"), Qt.RightButton)
    assert not _in(panel, "renderAgainItem")[0].isEnabled()


# --- the window and the bridge ----------------------------------------------------------------

def test_the_window_asks_about_rights_before_building():
    main = (SCOPE_DIR / "main.qml").read_text(encoding="utf-8")
    assert "onRenderRequested: function(path, fmt) { requestRender(path, fmt) }" in main
    request = main.split("function requestRender(", 1)[1].split("\n    }\n", 1)[0]
    assert "backend.renderNote(" in request and "renderNoteDialog.openFor(" in request
    assert "renderOffersFor: function(path)" in main and "backend.renderOffers(" in main
    assert "RenderNoteDialog {" in main


@pytest.fixture
def backend(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv(env_name("SCOPE_START_DAEMON"), "0")
    monkeypatch.setenv(env_name("DESK_BACKEND"), "none")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    import apps.Scope.Scope as S
    from core.scope_api import ScopeApi
    app = QGuiApplication.instance() or QGuiApplication([])
    return S.Backend(ScopeApi(str(tmp_path)), app, QQmlApplicationEngine())


def test_the_bridge_builds_in_the_background_and_says_so(backend, tmp_path, monkeypatch):
    source = tmp_path / "Bericht.md"
    source.write_text("x")
    monkeypatch.setattr(backend._api, "render_file",
                        lambda path, fmt: {"ok": True, "path": str(tmp_path / "Bericht.pdf"), "message": ""})
    done = []
    backend.renderDone.connect(lambda *args: done.append(args))
    backend.renderFile(str(source), "pdf")
    for _ in range(60):  # the signal crosses from the pool's thread: let the loop run
        if done:
            break
        QTest.qWait(50)
    assert done == [(str(source), "pdf", True, str(tmp_path / "Bericht.pdf"), "")]


def test_the_bridge_passes_offers_and_note_on(backend, tmp_path):
    source = tmp_path / "Bericht.md"
    source.write_text("x")
    assert backend.renderOffers(str(source))[:2] == ["pdf", "docx"]
    assert backend.renderNote(str(source), "pdf") == ""
    groups = _variant(backend.renderGroups())
    assert groups["print"] == ["pdf"] and "odp" in groups["transform"]


def test_the_bridge_prints_in_the_background_and_says_so(backend, tmp_path, monkeypatch):
    source = tmp_path / "Bericht.md"
    source.write_text("x")
    monkeypatch.setattr(backend._api, "print_file", lambda path, printer: {"ok": True, "message": ""})
    monkeypatch.setattr(backend._api, "render_printers", lambda: [{"name": "Brother_HL", "label": "Büro"}])
    assert _variant(backend.renderPrinters()) == [{"name": "Brother_HL", "label": "Büro"}]
    done = []
    backend.printDone.connect(lambda *args: done.append(args))
    backend.printFile(str(source), "Brother_HL")
    for _ in range(60):
        if done:
            break
        QTest.qWait(50)
    assert done == [(str(source), "Brother_HL", True, "")]


def test_the_window_prints_and_says_so_meanwhile():
    main = (SCOPE_DIR / "main.qml").read_text(encoding="utf-8")
    assert "onPrintRequested: function(path, printer) { startPrint(path, printer) }" in main
    start = main.split("function startPrint(", 1)[1].split("\n    }\n", 1)[0]
    assert "backend.printFile(path, printer)" in start and "printingJobs" in start
    done = main.split("function onPrintDone(", 1)[1].split("\n        }\n", 1)[0]
    assert "printingJobs" in done and "showReport(" in done
    assert "printers: window.renderPrinterList" in main


def test_while_it_is_made_the_panel_says_so(panel):
    root = _named(panel, "panel")
    busy = _named(panel, "renderBusy")
    assert busy is not None and not busy.isVisible()
    root.setProperty("busyText", "Bericht.pdf is being made – one moment")
    QTest.qWait(50)
    assert busy.isVisible()
    texts = [i.property("text") for i in _walk(busy) if i.property("text")]
    assert "Bericht.pdf is being made – one moment" in texts
    spinner = [i for i in _walk(busy) if "BusyIndicator" in i.metaObject().className()]
    assert spinner and spinner[0].property("running")
    root.setProperty("busyText", "")
    QTest.qWait(50)
    assert not busy.isVisible()


def test_seen_from_another_folder_a_line_at_the_bottom_says_so():
    main = (SCOPE_DIR / "main.qml").read_text(encoding="utf-8")
    busy = main.split("readonly property string renderBusyText:", 1)[1].split("\n    }\n", 1)[0]
    assert "job.dir !== here" in busy
    assert "busyText: window.renderBusyText" in main


def test_what_is_being_made_stands_there_at_once_pale_with_a_spinner(panel):
    entry = _entry(panel, "Umzug.pdf")
    assert entry.opacity() < 1.0
    assert entry.property("nameNote") == "being made – please wait"
    spinners = [i for i in _walk(entry) if i.objectName() == "busySpinner" and i.isVisible()]
    assert spinners and spinners[0].property("running")
    assert not [i for i in _walk(_entry(panel, "Bild.png")) if i.objectName() == "busySpinner" and i.isVisible()]


def test_the_window_puts_what_is_being_made_into_the_list():
    main = (SCOPE_DIR / "main.qml").read_text(encoding="utf-8")
    apply = main.split("function applyEntries(", 1)[1].split("\n    }\n", 1)[0]
    assert "withRenderPending(" in apply
    start = main.split("function startRender(", 1)[1].split("\n    }\n", 1)[0]
    assert "applyEntries(fileItemsAll)" in start  # shown at once, before Pandoc is done
    done = main.split("function onRenderDone(", 1)[1].split("\n        }\n", 1)[0]
    assert done.count("updateFiles()") >= 1 and "if (ok)" not in done.split("updateFiles()")[0]


def test_the_bridge_opens_a_mail_in_the_background_and_says_so(backend, tmp_path, monkeypatch):
    source = tmp_path / "Bericht.md"
    source.write_text("x")
    asked = []
    monkeypatch.setattr(backend._api, "mail_file",
                        lambda path, attach: asked.append(attach) or {"ok": False, "message": "kein Mailer"})
    done = []
    backend.mailDone.connect(lambda *args: done.append(args))
    backend.mailFile(str(source), True)
    for _ in range(60):
        if done:
            break
        QTest.qWait(50)
    assert asked == [True] and done == [(str(source), False, "kein Mailer")]


def test_the_window_sends_mails_to_the_mail_program_not_to_render():
    main = (SCOPE_DIR / "main.qml").read_text(encoding="utf-8")
    request = main.split("function requestRender(", 1)[1].split("\n    }\n", 1)[0]
    assert request.index('startMail(path, fmt === "email_pdf")') < request.index("backend.renderNote(")
    start = main.split("function startMail(", 1)[1].split("\n    }\n", 1)[0]
    assert "backend.mailFile(path, attachPdf)" in start and "mailingJobs" in start
    done = main.split("function onMailDone(", 1)[1].split("\n        }\n", 1)[0]
    assert "mailingJobs" in done and "showReport(" in done
    busy = main.split("readonly property string renderBusyText:", 1)[1].split("\n    }\n", 1)[0]
    assert "mailingJobs" in busy
