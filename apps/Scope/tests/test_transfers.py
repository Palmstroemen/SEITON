"""Copy, cut and paste in the background, and the system clipboard (apps/Scope/transfers.py)."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QMimeData, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest

SCOPE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCOPE_DIR))
sys.path.insert(0, str(SCOPE_DIR.parents[1]))

import transfers  # noqa: E402
from core.brand import META_DIR  # noqa: E402
from core.scope_api import ScopeApi  # noqa: E402


def _app():
    return QGuiApplication.instance() or QGuiApplication([])


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _empty_clipboard_after():
    # Qt's offscreen platform crashes at exit while its clipboard holds data (a real X
    # server does not): leave it empty.
    yield
    if QGuiApplication.instance() is not None:
        QGuiApplication.clipboard().clear()


def _setup(tmp_path):
    root = tmp_path / "lab"
    (root / META_DIR).mkdir(parents=True)
    (root / META_DIR / "Project.md").write_text("# SEITON Project\n")
    (root / "A").mkdir()
    (root / "B").mkdir()
    (root / "A" / "doc.txt").write_text("hallo")
    return root, ScopeApi(str(root))


def _run(runner, kind, args):
    results, progress = [], []
    runner.done.connect(lambda i, r: results.append(r))
    runner.progress.connect(lambda *a: progress.append(a))
    runner.start(kind, args)
    for _ in range(200):
        QTest.qWait(10)
        if results:
            break
    return results[0], progress


def test_the_mime_data_speaks_to_nemo_and_dolphin():
    _app()
    data = transfers.clipboard_mime(["/tmp/a b.txt"], cut=True)
    assert bytes(data.data(transfers.GNOME)).decode().startswith("cut\nfile:///tmp/a%20b.txt")
    assert bytes(data.data(transfers.KDE_CUT)) == b"1"
    assert transfers.read_clipboard_mime(data) == {"paths": ["/tmp/a b.txt"], "cut": True, "own": True}


def test_what_nemo_copied_is_read():
    _app()
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile("/tmp/x.txt")])
    data.setData(transfers.GNOME, b"copy\nfile:///tmp/x.txt")
    assert transfers.read_clipboard_mime(data) == {"paths": ["/tmp/x.txt"], "cut": False, "own": False}


def test_copy_to_the_clipboard_runs_in_the_background_and_reports(tmp_path):
    _app()
    root, api = _setup(tmp_path)
    runner = transfers.TransferRunner(api)
    clip = tmp_path / "Clipboard"
    result, progress = _run(runner, "clip_copy", {"sources": [str(root / "A" / "doc.txt")], "clipDir": str(clip)})
    assert result["ok"] and result["job"] == "clip_copy"
    assert (clip / "doc.txt").exists()
    assert progress and progress[-1][1] == 1 and progress[-1][2] == 1


def test_paste_takes_the_batch_asked_for(tmp_path):
    _app()
    root, api = _setup(tmp_path)
    runner = transfers.TransferRunner(api)
    clip = tmp_path / "Clipboard"
    _run(runner, "clip_copy", {"sources": [str(root / "A" / "doc.txt")], "clipDir": str(clip)})
    result, _ = _run(runner, "paste", {"clipDir": str(clip), "index": 0, "target": str(root / "B")})
    assert result["ok"] and (root / "B" / "doc.txt").exists()


def test_a_failing_job_still_reports(tmp_path):
    _app()
    root, api = _setup(tmp_path)
    runner = transfers.TransferRunner(api)
    result, _ = _run(runner, "paste", {"clipDir": str(tmp_path / "none"), "index": 0, "target": str(root / "B")})
    assert result["ok"] is False


def test_an_unknown_kind_is_refused(tmp_path):
    _app()
    _root, api = _setup(tmp_path)
    assert transfers.TransferRunner(api).start("format_disk", {}) == 0
