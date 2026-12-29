"""The properties dialog ("Designdocument File browser.md", step 2) against a fake backend:
what it shows, the folder count arriving later, and the Linux rights table."""
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Q_ARG, QMetaObject, QObject, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

SCOPE_DIR = Path(__file__).resolve().parents[1]
_KEEP = []


def _app():
    return QGuiApplication.instance() or QGuiApplication([])


class FakeBackend(QObject):
    propertiesSizeReady = Signal(str, "QVariantMap")

    def __init__(self, props):
        super().__init__()
        self.props = props
        self.modes = []
        self.sizes = []

    @Slot(str, result="QVariantMap")
    def entryProperties(self, path):
        return dict(self.props)

    @Slot(str, int, result="QVariantMap")
    def setLinuxMode(self, path, mode):
        self.modes.append(mode)
        self.props["mode"] = mode
        return {"ok": True, "reason": "", "mode": mode}

    @Slot(str)
    def requestPropertiesSize(self, path):
        self.sizes.append(path)

    @Slot()
    def cancelPropertiesSize(self):
        pass

    @Slot(str, result="QVariantMap")
    def appsForEntry(self, path):
        default = self.props["defaultApp"]["id"]
        return {"ok": True, "mime": "text/markdown", "apps": [
            {"id": i, "name": n, "icon": "", "isDefault": i == default, "fits": "exact"}
            for i, n in (("x.desktop", "Writer"), ("y.desktop", "Editor"))]}

    @Slot(str, str, result="QVariantMap")
    def setDefaultApp(self, path, app):
        self.defaults = getattr(self, "defaults", []) + [app]
        self.props["defaultApp"] = {"id": app, "name": {"x.desktop": "Writer", "y.desktop": "Editor"}[app]}
        return {"ok": True, "reason": "", "mime": "text/markdown"}


def _props(**over):
    base = {
        "ok": True, "reason": "", "name": "Rechnung.md", "path": "/p/Garten/Rechnung.md",
        "location": "/p/Garten", "isDir": False, "isLink": False, "linkTarget": "",
        "mime": "text/markdown", "size": 2048, "created": "", "modified": "2026-12-29T10:00:00+01:00",
        "owner": "oliver", "group": "oliver", "isOwner": True, "mode": 0o640, "modeText": "rw-r-----",
        "fsType": "ext4", "linuxRights": True, "defaultApp": {"id": "x.desktop", "name": "Writer"},
        "project": {"root": "/p/Garten", "name": "Garten"}, "tags": [],
        "acl": {"hasAcls": True, "me": "oliver", "mine": ["read", "write"], "canEdit": False,
                "principals": [{"name": "Buchhalter", "kind": "role", "key": "buchhalter",
                                "rights": ["read"]}]},
    }
    base.update(over)
    return base


def _open(tmp_path, props):
    _app()
    backend = FakeBackend(props)
    qml = tmp_path / "host.qml"
    qml.write_text(
        'import QtQuick 2.15\nimport QtQuick.Controls 2.15\n'
        f'import "{(SCOPE_DIR / "Dialogs").as_uri()}"\n'
        'ApplicationWindow { id: window; width: 1000; height: 800; visible: true\n'
        '  property color dialogPanelBg: "white"; property color dialogPanelBorder: "gray"\n'
        '  property color dialogTextStrong: "black"; property color dialogTextMuted: "gray"\n'
        '  property int baseFont: 14\n  property var reports: []\n'
        '  function hasBackend() { return true }\n'
        '  function showReport(t) { reports = reports.concat([t]) }\n'
        '  function requestOpenWith(p) {}\n  function openAclRoleDialog(p, k, n, r) {}\n'
        '  function openAclPersonDialog(p, k) {}\n'
        '  PropertiesDialog { objectName: "dialog"; window: window }\n'
        '}\n', encoding="utf-8")
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("backend", backend)
    engine.load(str(qml))
    assert engine.rootObjects(), "host did not load"
    root = engine.rootObjects()[0]
    dialog = root.findChild(QObject, "dialog")
    QMetaObject.invokeMethod(dialog, "openFor", Q_ARG("QVariant", props["path"]))
    QTest.qWait(30)
    _KEEP.extend([engine, backend])
    return root, dialog, backend


def _walk(item):
    yield item
    for child in item.childItems():
        yield from _walk(child)


def _find(dialog, name):
    """By objectName; Repeater delegates are only visual children (childItems)."""
    found = dialog.findChild(QObject, name)
    if found is not None:
        return found
    for top in dialog.findChildren(QQuickItem):
        for item in _walk(top):
            if item.objectName() == name:
                return item
    return None


def _text(dialog, name):
    return _find(dialog, name).property("text")


def test_a_file_shows_project_rights_type_and_program(tmp_path):
    _root, dialog, _backend = _open(tmp_path, _props())
    assert dialog.property("opened")
    assert _text(dialog, "projectName") == "Garten"
    assert _text(dialog, "mineText") == "read, write"
    assert _text(dialog, "typeText") == "text/markdown"
    assert _text(dialog, "defaultApp") == "Writer"
    assert _text(dialog, "sizeText").endswith("KB")


def test_a_folder_is_counted_in_the_background(tmp_path):
    props = _props(name="Garten", path="/p/Garten", isDir=True, mime="inode/directory", size=0)
    _root, dialog, backend = _open(tmp_path, props)
    assert backend.sizes == ["/p/Garten"]
    assert _text(dialog, "typeText") == "Project"
    assert "counting" in _text(dialog, "sizeText")
    backend.propertiesSizeReady.emit("/p/Garten", {"bytes": 1024, "files": 3, "folders": 1, "complete": True})
    QTest.qWait(10)
    assert "3 files, 1 folders" in _text(dialog, "sizeText")


def test_the_owner_toggles_a_bit(tmp_path):
    _root, dialog, backend = _open(tmp_path, _props())
    others_read = _find(dialog, "modeBit_2_0")
    assert others_read.property("checked") is False
    QMetaObject.invokeMethod(dialog, "toggleBit", Q_ARG("QVariant", 2), Q_ARG("QVariant", 0))
    QTest.qWait(10)
    assert backend.modes == [0o644]
    assert _find(dialog, "modeBit_2_0").property("checked") is True


def test_not_the_owner_cannot_toggle(tmp_path):
    _root, dialog, _backend = _open(tmp_path, _props(isOwner=False))
    assert _find(dialog, "modeBit_0_0").property("enabled") is False


def test_a_drive_without_linux_rights_says_so(tmp_path):
    _root, dialog, _backend = _open(tmp_path, _props(linuxRights=False, fsType="vfat"))
    assert _text(dialog, "noLinuxRights") == "This drive has no Linux rights."
    assert _find(dialog, "modeTable").property("visible") is False


def test_another_program_becomes_the_default(tmp_path):
    _root, dialog, backend = _open(tmp_path, _props())
    QMetaObject.invokeMethod(dialog, "showApps")
    QTest.qWait(10)
    assert _find(dialog, "propertiesApps").property("visible") is True
    QMetaObject.invokeMethod(dialog, "makeDefault", Q_ARG("QVariant", "y.desktop"))
    QTest.qWait(10)
    assert backend.defaults == ["y.desktop"]
    assert _text(dialog, "defaultApp") == "Editor"
