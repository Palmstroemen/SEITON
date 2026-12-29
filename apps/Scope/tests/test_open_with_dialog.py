"""Open with: the system's programs for the kind, "always" makes the pick the default, or a
command of one's own (Designdocument File browser.md, step 2)."""
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QMetaObject, QObject, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtTest import QTest

SCOPE_DIR = Path(__file__).resolve().parents[1]
_KEEP = []


class FakeBackend(QObject):
    def __init__(self):
        super().__init__()
        self.calls = []

    @Slot(str, result="QVariantMap")
    def appsForEntry(self, path):
        return {"ok": True, "mime": "text/markdown", "apps": [
            {"id": "x.desktop", "name": "Writer", "icon": "", "isDefault": True, "fits": "exact"},
            {"id": "y.desktop", "name": "Editor", "icon": "", "isDefault": False, "fits": "related"}]}

    @Slot(str, str, result="QVariantMap")
    def openWithApp(self, path, app):
        self.calls.append(("open", path, app))
        return {"ok": True, "reason": ""}

    @Slot(str, str, result="QVariantMap")
    def setDefaultApp(self, path, app):
        self.calls.append(("default", path, app))
        return {"ok": True, "reason": "", "mime": "text/markdown"}


def _open(tmp_path):
    QGuiApplication.instance() or QGuiApplication([])
    backend = FakeBackend()
    qml = tmp_path / "host.qml"
    qml.write_text(
        'import QtQuick 2.15\nimport QtQuick.Controls 2.15\n'
        f'import "{(SCOPE_DIR / "Dialogs").as_uri()}"\n'
        'ApplicationWindow { id: window; width: 1000; height: 800; visible: true\n'
        '  property color dialogPanelBg: "white"; property color dialogPanelBorder: "gray"\n'
        '  property color dialogTextStrong: "black"; property color dialogTextMuted: "gray"\n'
        '  property color dialogInputBg: "white"; property color dialogInputBorder: "gray"\n'
        '  property color dialogInputText: "black"; property color dialogInputPlaceholder: "gray"\n'
        '  property int baseFont: 14\n  property string pendingOpenWithPath: "/p/a.md"\n'
        '  property var commands: []\n'
        '  function hasBackend() { return true }\n  function showReport(t) {}\n'
        '  function _setDialogButtonText(d, b, t) {}\n'
        '  function performOpenWith(p, c) { commands = commands.concat([c]); return true }\n'
        '  OpenWithDialog { objectName: "dialog"; window: window }\n'
        '}\n', encoding="utf-8")
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("backend", backend)
    engine.load(str(qml))
    root = engine.rootObjects()[0]
    dialog = root.findChild(QObject, "dialog")
    QMetaObject.invokeMethod(dialog, "open")
    QTest.qWait(30)
    _KEEP.extend([engine, backend])
    return root, dialog, backend


def test_the_default_is_picked_and_opens(tmp_path):
    _root, dialog, backend = _open(tmp_path)
    assert dialog.findChild(QObject, "appList").property("picked") == "x.desktop"
    QMetaObject.invokeMethod(dialog, "accept")
    QTest.qWait(10)
    assert backend.calls == [("open", "/p/a.md", "x.desktop")]


def test_always_makes_the_pick_the_default_first(tmp_path):
    _root, dialog, backend = _open(tmp_path)
    dialog.findChild(QObject, "appList").setProperty("picked", "y.desktop")
    dialog.findChild(QObject, "alwaysBox").setProperty("checked", True)
    QMetaObject.invokeMethod(dialog, "accept")
    QTest.qWait(10)
    assert backend.calls == [("default", "/p/a.md", "y.desktop"), ("open", "/p/a.md", "y.desktop")]


def test_a_command_of_ones_own_wins(tmp_path):
    root, dialog, backend = _open(tmp_path)
    dialog.findChild(QObject, "ownCommand").setProperty("text", "kate")
    QMetaObject.invokeMethod(dialog, "accept")
    QTest.qWait(10)
    assert backend.calls == []
    commands = root.property("commands")
    assert (commands.toVariant() if hasattr(commands, "toVariant") else commands) == ["kate"]
