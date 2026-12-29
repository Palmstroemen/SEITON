"""Keys of the file list and copy/paste/undo of a window ("Designdocument File browser.md",
step 1): arrows and typing in FilesPanel, the Ctrl+V walk through the Clipboard in FileOps."""
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Q_ARG, QMetaObject, QObject, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest

SCOPE_DIR = Path(__file__).resolve().parents[1]


def _app():
    return QGuiApplication.instance() or QGuiApplication([])


def _call(obj, name, *args):
    QMetaObject.invokeMethod(obj, name, *[Q_ARG("QVariant", a) for a in args])


def _prop(obj, name):
    value = obj.property(name)
    return value.toVariant() if hasattr(value, "toVariant") else value


def _walk(item):
    yield item
    for child in item.childItems():
        yield from _walk(child)


def _panel(tmp_path, names, style="smallIcon"):
    _app()
    qml = tmp_path / "host.qml"
    entries = ",".join(
        f'{{name: "{n}", isDir: false, isEmbryo: false, isVirtual: false, path: "/x/{n}"}}' for n in names)
    qml.write_text(
        f'import QtQuick 2.15\nimport "{SCOPE_DIR.as_uri()}"\n'
        'Item { id: host; width: 900; height: 600\n'
        '  property var picked: []\n'
        '  ListModel { id: files }\n'
        f'  Component.onCompleted: {{ var all = [{entries}]; for (var i = 0; i < all.length; i++) files.append(all[i]) }}\n'
        f'  FilesPanel {{ objectName: "panel"; anchors.fill: parent; itemsModel: files; currentPath: "/x"; itemStyle: "{style}"\n'
        '    onItemActivated: function(path, ctrl, shift) { host.picked = host.picked.concat([path + (shift ? "+" : "")]) } }\n'
        '}\n', encoding="utf-8")
    view = QQuickView()
    view.setSource(QUrl.fromLocalFile(str(qml)))
    assert view.status() == QQuickView.Ready, [e.toString() for e in view.errors()]
    view.show()
    QTest.qWait(50)
    root = view.rootObject()
    grid = next(i for i in _walk(root) if i.objectName() == "filesGrid")
    grid.forceActiveFocus()
    QTest.qWait(10)
    return view, root, grid


def test_arrows_walk_the_list_and_shift_extends(tmp_path):
    view, root, _grid = _panel(tmp_path, ["a", "b", "c", "d"])
    QTest.keyClick(view, Qt.Key_Down)
    QTest.keyClick(view, Qt.Key_Down)
    QTest.keyClick(view, Qt.Key_Down, Qt.ShiftModifier)
    QTest.keyClick(view, Qt.Key_Up)
    QTest.keyClick(view, Qt.Key_End)
    picked = _prop(root, "picked")
    view.close()
    assert picked == ["/x/a", "/x/b", "/x/c+", "/x/b", "/x/d"]


def test_typing_jumps_to_the_first_name_so_begun(tmp_path):
    view, root, _grid = _panel(tmp_path, ["Apfel", "Birne", "Brot", "Citrone"])
    for char in "br":
        QTest.keyClick(view, char)
    picked = _prop(root, "picked")
    view.close()
    assert picked[-1] == "/x/Brot"


def test_tiles_go_down_a_whole_row(tmp_path):
    view, root, grid = _panel(tmp_path, [f"f{i}" for i in range(12)], style="largeIcon")
    columns = int(grid.property("width") // grid.property("cellWidth"))
    QTest.keyClick(view, Qt.Key_Right)  # the first one
    QTest.keyClick(view, Qt.Key_Down)
    picked = _prop(root, "picked")
    view.close()
    assert columns > 1
    assert picked == ["/x/f0", f"/x/f{columns}"]


class FakeApi(QObject):
    transferProgress = Signal(int, int, int, "qlonglong", "qlonglong")
    transferDone = Signal(int, "QVariantMap")

    def __init__(self, batches, conflicts=()):
        super().__init__()
        self.batches = batches
        self.conflicts = list(conflicts)
        self.started = []
        self.undone = []

    @Slot(str, "QVariantMap", result=int)
    def startTransfer(self, kind, args):
        self.started.append((kind, dict(args)))
        return len(self.started)

    @Slot(int)
    def cancelTransfer(self, job):
        pass

    @Slot("QVariantList", str, result="QVariantList")
    def transferConflicts(self, sources, target):
        return self.conflicts

    @Slot(str, result="QVariantList")
    def clipBatches(self, clip):
        return self.batches

    @Slot(result="QVariantMap")
    def foreignClipboard(self):
        return {"paths": [], "cut": False}

    @Slot("QVariantMap", result="QVariantMap")
    def undoStep(self, step):
        self.undone.append(step)
        return {"ok": True, "done": step.get("steps", []), "failed": []}


_KEEP = []


def _ops(tmp_path, api):
    _app()
    engine = QQmlEngine()
    engine.rootContext().setContextProperty("fakeApi", api)
    qml = tmp_path / "ops.qml"
    qml.write_text(
        f'import QtQuick 2.15\nimport QtQuick.Controls 2.15\nimport "{SCOPE_DIR.as_uri()}"\n'
        'ApplicationWindow { id: w; width: 800; height: 600\n'
        '  property var selectedEntryPaths: ["/p/a"]\n'
        '  property string cwp: "/p"\n'
        '  property color dialogPanelBg: "white"; property color dialogPanelBorder: "gray"\n'
        '  property color dialogTextStrong: "black"; property color dialogTextMuted: "gray"\n'
        '  property int baseFont: 12\n'
        '  property var reports: []\n'
        '  property int refreshed: 0\n'
        '  function resolveClipboardPath() { return "/clip" }\n'
        '  function currentFilesPath() { return "/p" }\n'
        '  function filesCreateTarget(p) { return p }\n'
        '  function showReport(t) { reports = reports.concat([t]) }\n'
        '  function refreshAfterStructureChange() { refreshed++ }\n'
        '  function followPlace(p) {}\n'
        '  function _moveReasonText(c) { return c }\n'
        '  FileOps { objectName: "ops"; window: w; api: fakeApi }\n'
        '}\n', encoding="utf-8")
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(qml)))
    window = component.create()
    assert window is not None, [e.toString() for e in component.errors()]
    ops = window.findChild(QObject, "ops")
    _KEEP.append((engine, component, window))  # the window lives as long as the test
    return engine, window, ops


def _done(api, job, result):
    api.transferDone.emit(job, result)
    QTest.qWait(5)


def test_ctrl_v_walks_back_and_shift_takes_the_same_again(tmp_path):
    api = FakeApi([{"paths": ["/clip/new"], "cut": False}, {"paths": ["/clip/old"], "cut": False}])
    engine, window, ops = _ops(tmp_path, api)
    for again in (False, False, True, False):
        _call(ops, "paste", again)
        _done(api, len(api.started), {"kind": "copy", "done": [], "undo": {"steps": []}})
    pastes = [args["index"] for kind, args in api.started]
    reports = _prop(window, "reports")
    window.close()
    # newest, the one before, the same again; then there is nothing older
    assert pastes == [0, 1, 1]
    assert reports and "older" in reports[-1].lower()


def test_a_new_copy_starts_at_the_newest_again(tmp_path):
    api = FakeApi([{"paths": ["/clip/new"], "cut": False}, {"paths": ["/clip/old"], "cut": False}])
    engine, window, ops = _ops(tmp_path, api)
    _call(ops, "paste", False)
    _done(api, 1, {"kind": "copy", "done": [], "undo": {"steps": []}})
    _call(ops, "copySelection", False)
    _done(api, 2, {"kind": "copy", "job": "clip_copy", "done": [], "undo": {"steps": []}})
    _call(ops, "paste", False)
    window.close()
    assert api.started[1][0] == "clip_copy"
    assert api.started[2][1]["index"] == 0


def test_a_cut_batch_leaves_so_the_pointer_stays(tmp_path):
    api = FakeApi([{"paths": ["/clip/cut"], "cut": True}, {"paths": ["/clip/old"], "cut": False}])
    engine, window, ops = _ops(tmp_path, api)
    _call(ops, "paste", False)
    window.close()
    assert ops.property("clipPointer") == 0


def test_conflicts_ask_first(tmp_path):
    api = FakeApi([{"paths": ["/clip/a"], "cut": False}], conflicts=["a"])
    engine, window, ops = _ops(tmp_path, api)
    _call(ops, "paste", False)
    QTest.qWait(20)
    dialog = window.findChild(QObject, "transferConflictDialog")
    opened = dialog.property("visible")
    started_before = list(api.started)
    dialog.chosen.emit("replace")
    window.close()
    assert opened and started_before == []
    assert api.started[0][1]["onConflict"] == "replace"


def test_undo_takes_back_the_last_step_and_keeps_twenty(tmp_path):
    api = FakeApi([])
    engine, window, ops = _ops(tmp_path, api)
    for i in range(25):
        _call(ops, "pushUndo", {"kind": "x", "steps": [{"kind": "created", "path": f"/p/{i}"}]})
    assert len(_prop(ops, "undoSteps")) == 20
    _call(ops, "undo")
    window.close()
    assert api.undone[0]["steps"][0]["path"] == "/p/24"
    assert window.property("refreshed") == 1


def test_finished_transfer_is_remembered_for_undo(tmp_path):
    api = FakeApi([])
    engine, window, ops = _ops(tmp_path, api)
    _call(ops, "duplicateSelection")
    _done(api, 1, {"kind": "copy", "done": [{"source": "/p/a", "destination": "/p/a (copy)"}],
                   "undo": {"kind": "copy", "steps": [{"kind": "created", "path": "/p/a (copy)"}]}})
    window.close()
    assert len(_prop(ops, "undoSteps")) == 1
    assert window.property("refreshed") == 1
