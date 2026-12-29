"""The preview pane ("Designdocument File browser.md", step 4): what it shows for each kind,
F7 and the button in the window, the selected entry's preview, and that it is remembered."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Q_ARG, QMetaObject, QPoint, Qt, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest

SCOPE_DIR = Path(__file__).resolve().parents[1]
REPO = SCOPE_DIR.parents[1]
sys.path.insert(0, str(REPO))


def _app():
    return QGuiApplication.instance() or QGuiApplication([])


def _walk(item):
    yield item
    for child in item.childItems():
        yield from _walk(child)


def _find(root, name):
    return next((i for i in _walk(root) if i.objectName() == name), None)


def _prop(obj, name):
    value = obj.property(name)
    return value.toVariant() if hasattr(value, "toVariant") else value


def _wait_for(check, ms=3000):
    for _ in range(ms // 20):
        if check():
            return True
        QTest.qWait(20)
    return check()


# --- the pane alone ----------------------------------------------------------------------

@pytest.fixture
def pane(tmp_path):
    _app()
    qml = tmp_path / "host.qml"
    qml.write_text(
        f'import QtQuick 2.15\nimport "{SCOPE_DIR.as_uri()}"\n'
        'Item { width: 400; height: 600\n'
        '  property var widths: []\n'
        '  PreviewPane { objectName: "pane"; anchors.right: parent.right; width: 300; height: 600\n'
        '    onWidthEdited: function(w) { parent.widths = parent.widths.concat([w]) } }\n'
        '}\n', encoding="utf-8")
    view = QQuickView()
    view.setSource(QUrl.fromLocalFile(str(qml)))
    assert view.status() == QQuickView.Ready, [e.toString() for e in view.errors()]
    view.show()
    QTest.qWait(30)
    root = view.rootObject()
    yield view, root, _find(root, "pane")
    view.close()


def _show(pane, **preview):
    pane.setProperty("preview", preview)
    QTest.qWait(30)


def test_nothing_selected_asks_for_a_selection(pane):
    _view, root, _p = pane
    message = _find(root, "previewMessage")
    assert message.property("visible") is True
    assert "Select" in message.property("text")


def test_markdown_is_rendered(pane):
    _view, root, p = pane
    _show(p, kind="markdown", name="Notiz.md", text="# Titel\n\nmit **fett**", size=20,
          truncated=False, baseUrl="file:///x/")
    body = _find(root, "previewMarkdown")
    assert body is not None and body.property("visible") is True
    assert p.property("rendersMarkdown") is True
    assert "Titel" in body.property("text")
    assert _find(root, "previewMessage").property("visible") is False
    assert _find(root, "previewCutNote").property("visible") is False


def test_text_shows_as_it_is_and_says_when_cut(pane):
    _view, root, p = pane
    _show(p, kind="text", name="log.txt", text="a\nb", size=999999, truncated=True)
    body = _find(root, "previewText")
    assert body is not None and p.property("rendersMarkdown") is False
    assert body.property("text") == "a\nb"
    assert _find(root, "previewCutNote").property("visible") is True


def test_a_picture_is_shown(pane, tmp_path):
    from PySide6.QtGui import QImage, QColor
    pic = tmp_path / "rot.png"
    image = QImage(40, 20, QImage.Format_RGB32)
    image.fill(QColor("red"))
    image.save(str(pic))
    _view, root, p = pane
    _show(p, kind="image", name="rot.png", image=pic.as_uri(), size=100)
    shown = _find(root, "previewImage")
    assert _wait_for(lambda: p.property("pictureReady") is True)
    assert shown.property("visible") is True
    assert _find(root, "previewTextFlick").property("visible") is False


def test_a_picture_that_cannot_be_read_says_so(pane, tmp_path):
    bad = tmp_path / "kaputt.png"
    bad.write_bytes(b"kein Bild")
    _view, root, p = pane
    _show(p, kind="image", name="kaputt.png", image=bad.as_uri(), size=8)
    message = _find(root, "previewMessage")
    assert _wait_for(lambda: message.property("visible") is True)
    assert "cannot be shown" in message.property("text")


def test_other_files_say_there_is_no_preview(pane):
    _view, root, p = pane
    _show(p, kind="other", name="Tabelle.ods", size=5000)
    assert "No preview" in _find(root, "previewMessage").property("text")
    assert _find(root, "previewName").property("text") == "Tabelle.ods"


def test_dragging_the_left_edge_makes_it_wider(pane):
    view, root, _p = pane
    # The pane's left edge is at x = 100 in the 400 px wide host.
    QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, QPoint(100, 300))
    QTest.mouseMove(view, QPoint(60, 300))
    QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, QPoint(60, 300))
    assert _prop(root, "widths")[-1] == 340



# --- the window --------------------------------------------------------------------------

@pytest.fixture
def scope(tmp_path):
    from core.scope_api import ScopeApi
    from apps.Scope.Scope import close_scope, load_scope
    root = tmp_path / "Projekte" / "Garten"
    (root / ".seiton").mkdir(parents=True)
    (root / ".seiton" / "Project.md").write_text("# SEITON Project\n", encoding="utf-8")
    (root / "Notiz.md").write_text("# Beete\n\nTomaten", encoding="utf-8")
    (root / "Liste.txt").write_text("Saatgut", encoding="utf-8")
    app = _app()
    engine = load_scope(ScopeApi(str(root)), app)
    window = engine.rootObjects()[0]
    app.processEvents()
    QMetaObject.invokeMethod(window, "goIntoFolder", Q_ARG("QVariant", str(root)))
    QTest.qWait(30)
    yield window, engine, root, app
    close_scope(engine, app)


def test_f7_opens_the_pane_and_it_shows_the_selected_file(scope):
    window, _engine, root, _app_ = scope
    content = window.contentItem()
    if window.property("previewPaneOpen"):
        QMetaObject.invokeMethod(window, "togglePreviewPane")
        QTest.qWait(10)
    assert _find(content, "previewPane").property("visible") is False
    window.requestActivate()
    QTest.qWait(20)
    QTest.keyClick(window, Qt.Key_F7)
    QTest.qWait(20)
    assert window.property("previewPaneOpen") is True
    assert _find(content, "previewPane").property("visible") is True
    window.setProperty("selectedEntryPaths", [str(root / "Notiz.md")])
    assert _wait_for(lambda: (_prop(window, "previewPaneData") or {}).get("kind") == "markdown")
    assert "Tomaten" in _prop(window, "previewPaneData")["text"]
    window.setProperty("selectedEntryPaths", [str(root / "Notiz.md"), str(root / "Liste.txt")])
    assert _wait_for(lambda: (_prop(window, "previewPaneData") or {}).get("name") == "Liste.txt")
    window.setProperty("selectedEntryPaths", [])
    assert _wait_for(lambda: _prop(window, "previewPaneData") == {})
    QTest.keyClick(window, Qt.Key_F7)
    QTest.qWait(10)
    assert window.property("previewPaneOpen") is False


def test_the_button_toggles_and_the_choice_is_remembered(scope):
    window, engine, _root, _app_ = scope
    backend = engine._backend
    before = window.property("previewPaneOpen")
    assert backend.filesPreviewOpen() is before   # read at start
    QMetaObject.invokeMethod(window, "togglePreviewPane")
    QTest.qWait(10)
    assert backend.filesPreviewOpen() is (not before)
    QMetaObject.invokeMethod(window, "setPreviewPaneWidth", Q_ARG("QVariant", 420))
    QTest.qWait(500)
    assert backend.filesPreviewWidth() == 420
    QMetaObject.invokeMethod(window, "togglePreviewPane")
    QTest.qWait(10)
    assert backend.filesPreviewOpen() is before
