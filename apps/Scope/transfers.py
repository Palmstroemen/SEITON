"""
Copy, cut, paste and duplicate for Scope's window, in the background
("apps/Scope/Designdocument File browser.md", step 1).

The work is core.scope_transfer (via ScopeApi); here it runs in a thread with progress and
cancel, and the system clipboard is kept in step:

- After Ctrl+C / Ctrl+X the system clipboard holds what now lies in SEITON's Clipboard folder,
  as every file manager reads it (text/uri-list, x-special/gnome-copied-files for Nemo and
  Nautilus, application/x-kde-cutselection for Dolphin), plus a mark of Scope's own.
- Ctrl+V pastes what another program copied when the system clipboard holds files without
  that mark; otherwise it takes the batches of the Clipboard folder, newest first.
"""
from __future__ import annotations

import itertools
import threading
from pathlib import Path
from typing import Dict, List

from PySide6.QtCore import QMimeData, QObject, QRunnable, QThreadPool, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication

from core.brand import COMMAND

OWN_MARK = f"application/x-{COMMAND}-scope-clip"
GNOME = "x-special/gnome-copied-files"
KDE_CUT = "application/x-kde-cutselection"

KINDS = ("clip_copy", "clip_cut", "paste", "copy", "move", "duplicate")


def clipboard_mime(paths: List[str], cut: bool) -> QMimeData:
    """The files as the desktop's file managers put and read them."""
    data = QMimeData()
    urls = [QUrl.fromLocalFile(p) for p in paths]
    data.setUrls(urls)
    gnome = "\n".join(["cut" if cut else "copy"] + [u.toString(QUrl.FullyEncoded) for u in urls])
    data.setData(GNOME, gnome.encode("utf-8"))
    data.setData(KDE_CUT, b"1" if cut else b"0")
    data.setData(OWN_MARK, b"1")
    return data


def read_clipboard_mime(data: QMimeData) -> Dict:
    """{paths, cut, own} of a system clipboard's content; paths empty when it holds no files."""
    if data is None:
        return {"paths": [], "cut": False, "own": False}
    paths = [u.toLocalFile() for u in data.urls() if u.isLocalFile()]
    cut = False
    if data.hasFormat(GNOME):
        first = bytes(data.data(GNOME)).decode("utf-8", "replace").split("\n", 1)[0].strip()
        cut = first == "cut"
    elif data.hasFormat(KDE_CUT):
        cut = bytes(data.data(KDE_CUT)).strip() == b"1"
    return {"paths": paths, "cut": cut, "own": data.hasFormat(OWN_MARK)}


class _Job(QRunnable):
    def __init__(self, runner: "TransferRunner", job_id: int, kind: str, args: Dict) -> None:
        super().__init__()
        self._runner, self._id, self._kind, self._args = runner, job_id, kind, args
        self.cancel = threading.Event()

    def run(self) -> None:
        api, a = self._runner._api, self._args
        sources = [str(s) for s in a.get("sources", [])]
        total = {"files": 0, "bytes": 0}
        if self._kind != "paste":
            total = api.transfer_measure(sources)

        def progress(files: int, size: int) -> None:
            self._runner.progress.emit(self._id, files, total["files"], size, total["bytes"])

        cancelled = self.cancel.is_set
        policy = str(a.get("onConflict") or "keep_both")
        try:
            if self._kind in ("clip_copy", "clip_cut"):
                result = api.clip_put(sources, a["clipDir"], self._kind == "clip_cut", progress, cancelled)
            elif self._kind == "paste":
                batch = api.clip_batches(a["clipDir"])[int(a.get("index", 0))]
                total = api.transfer_measure(batch["paths"])
                result = api.clip_paste(a["clipDir"], int(a.get("index", 0)), a["target"], policy, progress, cancelled)
            elif self._kind == "copy":
                result = api.copy_entries(sources, a["target"], policy, progress, cancelled)
            elif self._kind == "move":
                result = api.transfer_entries(sources, a["target"], policy, progress, cancelled)
            else:
                result = api.duplicate_entries(sources)
        except Exception as error:  # the window must hear the end, whatever happened
            result = {"ok": False, "kind": self._kind, "done": [], "errors": [{"source": "", "reason": str(error)}],
                      "undo": {"steps": []}}
        result["job"] = self._kind
        self._runner._finished(self._id, result)


class TransferRunner(QObject):
    # (id, files done, files in all, bytes done, bytes in all)
    progress = Signal(int, int, int, "qlonglong", "qlonglong")
    # (id, result as core.scope_transfer returns it, plus "job")
    done = Signal(int, "QVariantMap")
    # From the worker thread to this object's (the GUI) thread: the clipboard lives there.
    _ended = Signal(int, "QVariantMap")

    def __init__(self, api, parent=None) -> None:
        super().__init__(parent)
        self._api = api
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)  # one after the other, as the user gave them
        self._ids = itertools.count(1)
        self._jobs: Dict[int, _Job] = {}
        self._ended.connect(self._on_ended)

    def start(self, kind: str, args: Dict) -> int:
        if kind not in KINDS:
            return 0
        job_id = next(self._ids)
        job = _Job(self, job_id, kind, dict(args or {}))
        self._jobs[job_id] = job
        self._pool.start(job)
        return job_id

    def cancel(self, job_id: int) -> None:
        job = self._jobs.get(int(job_id))
        if job is not None:
            job.cancel.set()

    def _finished(self, job_id: int, result: Dict) -> None:
        self._ended.emit(job_id, result)  # worker thread: queued into the GUI thread

    @Slot(int, "QVariantMap")
    def _on_ended(self, job_id: int, result: Dict) -> None:
        self._jobs.pop(job_id, None)
        if result.get("job") in ("clip_copy", "clip_cut") and result.get("done"):
            self.put_on_clipboard([d["destination"] for d in result["done"]], result["job"] == "clip_cut")
        self.done.emit(job_id, result)

    def wait(self, msecs: int = 30000) -> bool:
        return self._pool.waitForDone(msecs)

    # --- the system clipboard -----------------------------------------------------------------

    @staticmethod
    def put_on_clipboard(paths: List[str], cut: bool) -> None:
        if QGuiApplication.instance() is None or not paths:
            return
        QGuiApplication.clipboard().setMimeData(clipboard_mime(paths, cut))

    @staticmethod
    def foreign_clipboard() -> Dict:
        """Files another program put on the system clipboard; paths empty when there are none
        or when the content is Scope's own (then the Clipboard folder is the source)."""
        app = QGuiApplication.instance()
        if app is None:
            return {"paths": [], "cut": False}
        found = read_clipboard_mime(QGuiApplication.clipboard().mimeData())
        if found["own"]:
            return {"paths": [], "cut": False}
        paths = [p for p in found["paths"] if Path(p).exists() or Path(p).is_symlink()]
        return {"paths": paths, "cut": found["cut"]}
