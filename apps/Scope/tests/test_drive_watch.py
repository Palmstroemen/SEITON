"""Scope's drive list from the GIO helper's lines, and its actions (step 3), against a fake
helper: a small Python script that prints what the real one would."""
import os
import sys
import textwrap
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication
from PySide6.QtTest import QTest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from apps.Scope.drive_watch import DriveWatch  # noqa: E402

FAKE = textwrap.dedent('''
    import json, sys, time
    kind = sys.argv[1]
    if kind == "watch":
        print("Gtk-WARNING: some noise")
        print(json.dumps({"drives": [{"id": "volume:A", "name": "Stick", "kind": "removable",
                                      "mounted": False, "path": ""}]}), flush=True)
        sys.stdin.read()  # until Scope closes it
    elif kind == "mount":
        print(json.dumps({"ok": True, "path": "/media/o/Stick", "error": ""}))
    else:
        print(json.dumps({"ok": False, "path": "", "error": "busy"}))
        sys.exit(1)
''')


def _watch(tmp_path):
    QCoreApplication.instance() or QCoreApplication([])
    script = tmp_path / "fake_helper.py"
    script.write_text(FAKE, encoding="utf-8")
    return DriveWatch(command=lambda *args: [sys.executable, str(script), *args])


def _wait(condition, ms=5000):
    for _ in range(ms // 20):
        if condition():
            return True
        QTest.qWait(20)
    return False


def test_the_watch_lines_become_the_drive_list(tmp_path):
    watch = _watch(tmp_path)
    seen = []
    watch.changed.connect(lambda found: seen.append(found))
    watch.start()
    try:
        assert _wait(lambda: seen)
        assert [d["name"] for d in seen[-1]] == ["Stick"]
        assert seen[-1][0]["free"] == -1  # not mounted: no space to tell
        assert watch.available
    finally:
        watch.stop()


def test_an_action_reports_its_result(tmp_path):
    watch = _watch(tmp_path)
    done = []
    watch.actionDone.connect(lambda kind, target, result: done.append((kind, target, result)))
    assert watch.act("mount", "volume:A")
    assert watch.act("eject", "volume:A")
    assert not watch.act("format", "volume:A")
    assert _wait(lambda: len(done) == 2)
    by_kind = {kind: result for kind, _target, result in done}
    assert by_kind["mount"] == {"ok": True, "path": "/media/o/Stick", "error": ""}
    assert by_kind["eject"] == {"ok": False, "path": "", "error": "busy"}
    watch.stop()


def test_without_a_system_python_there_are_no_drives(tmp_path):
    QCoreApplication.instance() or QCoreApplication([])
    watch = DriveWatch(command=lambda *args: ["/nonexistent/python3", *args])
    watch.start()
    QTest.qWait(200)
    assert watch.drives == []
    assert not watch.act("mount", "volume:A")
    watch.stop()


def test_refresh_measures_again(tmp_path):
    watch = _watch(tmp_path)
    seen = []
    watch.changed.connect(lambda found: seen.append(found))
    watch.start()
    try:
        assert _wait(lambda: seen)
        watch.refresh()
        assert _wait(lambda: len(seen) >= 2)
    finally:
        watch.stop()
