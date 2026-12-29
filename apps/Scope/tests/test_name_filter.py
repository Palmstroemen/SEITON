"""Filter while typing ("Designdocument File browser.md", step 4): Ctrl+F opens a field over
the file list, typing narrows the shown folder, Escape gives everything back, the arrow down
leads into the list. A new folder starts unfiltered."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Q_ARG, QMetaObject, Qt, QUrl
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
    return next(i for i in _walk(root) if i.objectName() == name)


def _prop(obj, name):
    value = obj.property(name)
    return value.toVariant() if hasattr(value, "toVariant") else value


# --- the field in FilesPanel ------------------------------------------------------------

@pytest.fixture
def panel(tmp_path):
    _app()
    qml = tmp_path / "host.qml"
    names = ["Apfel", "Birne", "Brot"]
    entries = ",".join(
        f'{{name: "{n}", isDir: false, isEmbryo: false, isVirtual: false, path: "/x/{n}"}}' for n in names)
    qml.write_text(
        f'import QtQuick 2.15\nimport "{SCOPE_DIR.as_uri()}"\n'
        'Item { id: host; width: 900; height: 600\n'
        '  property var typed: []\n  property var picked: []\n'
        '  ListModel { id: files }\n'
        f'  Component.onCompleted: {{ var all = [{entries}]; for (var i = 0; i < all.length; i++) files.append(all[i]) }}\n'
        '  FilesPanel { objectName: "panel"; anchors.fill: parent; itemsModel: files; currentPath: "/x"\n'
        '    onNameFilterEdited: function(text) { host.typed = host.typed.concat([text]) }\n'
        '    onItemActivated: function(path, ctrl, shift) { host.picked = host.picked.concat([path]) } }\n'
        '}\n', encoding="utf-8")
    view = QQuickView()
    view.setSource(QUrl.fromLocalFile(str(qml)))
    assert view.status() == QQuickView.Ready, [e.toString() for e in view.errors()]
    view.show()
    QTest.qWait(50)
    root = view.rootObject()
    yield view, root, _find(root, "panel")
    view.close()


def test_the_field_is_hidden_until_asked_for(panel):
    _view, root, _panel = panel
    assert _find(root, "nameFilterBar").property("visible") is False


def test_opening_focuses_the_field_and_typing_reports_each_change(panel):
    view, root, files = panel
    QMetaObject.invokeMethod(files, "openNameFilter")
    QTest.qWait(20)
    field = _find(root, "nameFilterField")
    assert _find(root, "nameFilterBar").property("visible") is True
    assert field.property("activeFocus") is True
    for char in "br":
        QTest.keyClick(view, char)
    QTest.qWait(10)
    assert _prop(root, "typed") == ["b", "br"]


def test_escape_empties_and_closes_the_field(panel):
    view, root, files = panel
    QMetaObject.invokeMethod(files, "openNameFilter")
    QTest.qWait(20)
    for char in "br":
        QTest.keyClick(view, char)
    QTest.keyClick(view, Qt.Key_Escape)
    QTest.qWait(20)
    assert _prop(root, "typed")[-1] == ""
    assert _find(root, "nameFilterBar").property("visible") is False
    assert _find(root, "filesGrid").property("activeFocus") is True


def test_arrow_down_leads_into_the_list_onto_the_first_entry(panel):
    view, root, files = panel
    QMetaObject.invokeMethod(files, "openNameFilter")
    QTest.qWait(20)
    QTest.keyClick(view, Qt.Key_Down)
    QTest.qWait(20)
    assert _find(root, "filesGrid").property("activeFocus") is True
    assert _prop(root, "picked") == ["/x/Apfel"]
    # The filter stays while one works in the list.
    assert _find(root, "nameFilterBar").property("visible") is True


# --- the window: the filter narrows the shown folder -----------------------------------

@pytest.fixture
def scope(tmp_path):
    from core.scope_api import ScopeApi
    from apps.Scope.Scope import close_scope, load_scope
    root = tmp_path / "Projekte" / "Garten"
    (root / ".seiton").mkdir(parents=True)
    (root / ".seiton" / "Project.md").write_text("# SEITON Project\n", encoding="utf-8")
    for name in ("Rechnung Mai.pdf", "Rechnung Juni.pdf", "Notizen.md"):
        (root / name).write_text("x", encoding="utf-8")
    (root / "Fotos").mkdir()
    app = _app()
    engine = load_scope(ScopeApi(str(root)), app)
    window = engine.rootObjects()[0]
    app.processEvents()
    yield window, root
    close_scope(engine, app)


def _go(window, path):
    QMetaObject.invokeMethod(window, "goIntoFolder", Q_ARG("QVariant", str(path)))
    QTest.qWait(30)



def _names(window):
    raw = _prop(window, "fileItemsRaw") or []
    return sorted(e.get("name") for e in raw)


def test_typing_narrows_the_shown_folder_and_empty_gives_all_back(scope):
    window, root = scope
    _go(window, root)
    assert "Notizen.md" in _names(window)
    window.setProperty("filesNameFilter", "rechnung")
    QTest.qWait(20)
    assert _names(window) == ["Rechnung Juni.pdf", "Rechnung Mai.pdf"]
    window.setProperty("filesNameFilter", "")
    QTest.qWait(20)
    assert "Notizen.md" in _names(window)


def test_a_new_folder_starts_unfiltered(scope):
    window, root = scope
    _go(window, root)
    window.setProperty("filesNameFilter", "rechnung")
    QTest.qWait(20)
    _go(window, root / "Fotos")
    assert window.property("filesNameFilter") == ""


def test_ctrl_f_in_the_window_opens_the_field(scope):
    window, root = scope
    _go(window, root)
    window.requestActivate()
    QTest.qWait(20)
    QTest.keyClick(window, Qt.Key_F, Qt.ControlModifier)
    QTest.qWait(30)
    content = window.contentItem()
    assert _find(content, "nameFilterBar").property("visible") is True
    for char in "mai":
        QTest.keyClick(window, char)
    QTest.qWait(30)
    assert _names(window) == ["Rechnung Mai.pdf"]
