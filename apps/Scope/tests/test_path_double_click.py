"""A double click on a folder of the path makes it the CWD, a single click only looks (2026-12-27):
also where the path stands in the templates row, the projects row hidden - there it only looked.
And a file dragged out of the window is handed on as other programs read it."""

import os
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QJSEngine  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

sys.path.insert(0, str(REPO))
from core.brand import META_DIR, env_name  # noqa: E402
from core.scope_api import ScopeApi  # noqa: E402
from apps.Scope.Scope import close_scope, load_scope  # noqa: E402


def _settle(app, seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


def _walk(item):
    yield item
    for child in item.childItems():
        yield from _walk(child)


@pytest.fixture
def scope(tmp_path, monkeypatch):
    monkeypatch.setenv(env_name("SCOPE_START_DAEMON"), "0")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    root = tmp_path / "Dokumente"
    (root / META_DIR).mkdir(parents=True)
    (root / META_DIR / "Project.md").write_text("# SEITON Project\n")
    (root / "Haus" / "Garten").mkdir(parents=True)
    app = QGuiApplication.instance() or QGuiApplication([])
    engine = load_scope(ScopeApi(str(root / "Haus" / "Garten")), app)
    window = engine.rootObjects()[0]
    window.resize(2400, 900)  # the whole path fits
    yield window, app, root
    close_scope(engine, app)


def _segment_centre(window, name):
    segment = next(i for i in _walk(window.contentItem())
                   if i.property("label") == name and i.property("segIndex") is not None
                   and i.isVisible() and i.width() > 0)
    return segment.mapToScene(QPointF(segment.width() / 2, segment.height() / 2)).toPoint()


def _rows(window, app, projects):
    window.setProperty("projectsBrowserVisible", projects)
    window.setProperty("templatesBrowserVisible", not projects)
    _settle(app, 0.6)


@pytest.mark.parametrize("projects_row", [True, False])
def test_a_double_click_goes_there_a_single_click_looks(scope, projects_row):
    window, app, root = scope
    _rows(window, app, projects_row)
    at = _segment_centre(window, "Haus")
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, at)
    _settle(app, 0.7)  # past the time of a double click
    assert window.property("cwp") == str(root / "Haus" / "Garten")
    assert window.property("committedCTDPath") == str(root / "Haus")

    at = _segment_centre(window, "Haus")
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, at)
    QTest.mouseDClick(window, Qt.LeftButton, Qt.NoModifier, at)
    _settle(app, 0.7)
    assert window.property("cwp") == str(root / "Haus")
    assert window.property("committedCTDPath") == str(root / "Haus")


def test_what_is_no_place_is_only_looked_at(scope):
    window, _app, root = scope
    assert window.isPlaceInPath(str(root))
    assert not window.isPlaceInPath(str(root / "Finanzen"))  # a suggestion, not on disk
    assert not window.isPlaceInPath(str(root / META_DIR))
    window.setProperty("lensState", {"active": True, "project": "Haus", "project_dir": str(root / "Haus"),
                                     "target": str(root / "Haus" / "Garten")})
    assert not window.isPlaceInPath(str(root / "Haus" / "Garten"))  # in the lens' frame
    assert not window.isPlaceInPath(str(root / "Haus"))
    assert window.isPlaceInPath(str(root))  # left of it: the lens goes along


def test_a_drag_out_of_the_window_carries_file_addresses():
    source = (REPO / "apps" / "Scope" / "js" / "DropUtils.js").read_text(encoding="utf-8")
    js = QJSEngine()
    assert not js.evaluate(source.replace(".pragma library", "")).isError()

    def uris(payload):
        return js.globalObject().property("payloadUris").call([js.toScriptValue(payload)]).toVariant()
    assert uris("/a b/Beet #1 & 50%.md") == ["file:///a%20b/Beet%20%231%20%26%2050%25.md"]
    assert uris('__SCOPE_PATHS__["/a/ü.md", "/a/c.md"]') == ["file:///a/%C3%BC.md", "file:///a/c.md"]
    assert uris("") == []
