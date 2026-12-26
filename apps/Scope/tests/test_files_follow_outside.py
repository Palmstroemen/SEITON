"""The FilesPanel follows its folder when another program changes it: PostFix names a new note
by its heading, a download arrives, a file is deleted in a shell - the list shows it soon after,
without a click in Scope. Only what one sees counts: Scope's own hidden files (.TagsHere.json,
.seiton) are written while listing, and listing again for them would never end."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QGuiApplication  # noqa: E402

sys.path.insert(0, str(REPO))
from core.scope_api import ScopeApi  # noqa: E402
from apps.Scope.Scope import close_scope, load_scope  # noqa: E402


@pytest.fixture
def scope(tmp_path):
    root = tmp_path / "Dokumente"
    (root / ".seiton").mkdir(parents=True)
    (root / ".seiton" / "Project.md").write_text("# SEITON Project\n", encoding="utf-8")
    (root / "Neue Notiz.md").write_text("# Neue Notiz\n\n", encoding="utf-8")
    (root / "Alt.md").write_text("alt\n", encoding="utf-8")
    app = QGuiApplication.instance() or QGuiApplication([])
    engine = load_scope(ScopeApi(str(root)), app)
    window = engine.rootObjects()[0]
    # The full list arrives after the quick one: settled first, else that late list looked
    # like following a change.
    arrived = []
    engine._backend.entriesReady.connect(lambda path, entries: arrived.append(path))
    _wait(app, lambda: arrived and "Alt.md" in _names(window))
    _wait(app, lambda: False, 0.5)
    yield app, window, root, engine._backend
    close_scope(engine, app)


def _wait(app, condition, seconds=5):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        if condition():
            return True
        time.sleep(0.02)
    return False


def _names(window):
    value = window.property("fileItemsAll")
    value = value.toVariant() if hasattr(value, "toVariant") else value
    names = ((e.toVariant() if hasattr(e, "toVariant") else e)["name"] for e in (value or []))
    return sorted(name for name in names if not name.startswith("."))


def test_a_file_renamed_outside_shows_its_new_name(scope):
    app, window, root, _backend = scope
    (root / "Neue Notiz.md").rename(root / "Alfred.md")
    assert _wait(app, lambda: _names(window) == ["Alfred.md", "Alt.md"]), _names(window)


def test_a_file_made_or_deleted_outside_comes_and_goes(scope):
    app, window, root, _backend = scope
    (root / "Neu.md").write_text("neu\n", encoding="utf-8")
    assert _wait(app, lambda: "Neu.md" in _names(window)), _names(window)
    (root / "Alt.md").unlink()
    assert _wait(app, lambda: "Alt.md" not in _names(window)), _names(window)


def test_hidden_files_written_there_list_nothing_again(scope):
    app, window, root, backend = scope
    lists = []
    backend.entriesReady.connect(lambda path, entries: lists.append(path))
    (root / ".TagsHere.json").write_text("{}", encoding="utf-8")
    (root / ".seiton" / "Desk.md").write_text("x\n", encoding="utf-8")
    _wait(app, lambda: False, 1.0)
    assert lists == []
