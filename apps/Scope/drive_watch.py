"""The drives for Scope's window: the GIO helper (core/drives_gio_helper.py) runs in "watch"
mode as a process of its own with the system's Python, and every line it writes becomes the
list QML shows. Mount, unmount, eject and connect run the helper once each.

Without a system Python that has GIO the list stays empty and `available` is False: Scope
works as before, only without drives.
"""

from __future__ import annotations

import json
import os
from typing import Callable, List, Optional

from PySide6.QtCore import QObject, QProcess, QRunnable, QThreadPool, QTimer, Signal, Slot

from core import drives
from core.brand import getenv

ACTIONS = ("mount", "unmount", "eject", "connect")


class DriveWatch(QObject):
    # The drives as core.drives.shown makes them.
    changed = Signal("QVariantList")
    # (kind, id or uri, {ok, path, error}) after an action.
    actionDone = Signal(str, str, "QVariantMap")

    RESTART_MS = 5000
    MAX_RESTARTS = 3

    def __init__(self, parent: Optional[QObject] = None,
                 command: Optional[Callable[..., List[str]]] = None) -> None:
        super().__init__(parent)
        if command is None and getenv("DRIVES") != "none":  # "none": the tests (conftest.py)
            python = next((p for p in drives.SYSTEM_PYTHONS if os.access(p, os.X_OK)), "")
            command = (lambda *args: drives.helper_command(python, *args)) if python else None
        self._command = command
        self._drives: list = []
        self._raw: list = []
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._seen_line = False
        self._restarts = 0
        self._stopping = False
        self._watch: Optional[QProcess] = None
        self._jobs: List[QProcess] = []
        self._buffer = b""

    @property
    def drives(self) -> list:
        return list(self._drives)

    @property
    def available(self) -> bool:
        return self._command is not None and (self._seen_line or self._watch is not None)

    def start(self) -> None:
        if self._command is None or self._stopping:
            return
        process = QProcess(self)
        args = self._command("watch")
        process.setProgram(args[0])
        process.setArguments(args[1:])
        process.setProcessChannelMode(QProcess.SeparateChannels)
        process.readyReadStandardOutput.connect(self._read)
        process.finished.connect(self._watch_ended)
        process.errorOccurred.connect(self._watch_failed)
        self._watch = process
        process.start()

    def stop(self) -> None:
        self._stopping = True
        self._pool.waitForDone(2000)
        for process in [self._watch, *self._jobs]:
            if process is None:
                continue
            process.closeWriteChannel()  # the helper ends when its stdin closes
            if not process.waitForFinished(1000):
                process.kill()
                process.waitForFinished(1000)
        self._watch = None
        self._jobs = []

    # --- the list --------------------------------------------------------------------------

    def _read(self) -> None:
        process = self.sender()
        self._buffer += bytes(process.readAllStandardOutput())
        *lines, self._buffer = self._buffer.split(b"\n")
        for line in lines:
            found = drives.parse(line.decode("utf-8", errors="replace"))
            if found is None:
                continue
            self._seen_line = True
            self._restarts = 0
            self._raw = found
            self._drives = drives.shown(found)
            self.changed.emit(self._drives)

    def refresh(self) -> None:
        """Free space anew (it changes while one copies), in the background: a network place
        that does not answer must not hold up the window."""
        if self._raw and not self._stopping:
            self._pool.start(_Space(self, list(self._raw)))

    def _spaced(self, raw: list, shown: list) -> None:
        if raw == self._raw and not self._stopping:
            self._drives = shown
            self.changed.emit(shown)

    def _watch_ended(self, *_args) -> None:
        self._watch = None
        if self._stopping:
            return
        # The helper died (session bus gone, GIO error): try again a few times, then give up.
        if self._restarts < self.MAX_RESTARTS:
            self._restarts += 1
            QTimer.singleShot(self.RESTART_MS, self.start)
        elif self._drives:
            self._drives = []
            self.changed.emit([])

    def _watch_failed(self, error) -> None:
        if error == QProcess.FailedToStart:
            self._command = None  # no such Python: no drives
            self._watch = None

    # --- actions ---------------------------------------------------------------------------

    @Slot(str, str, result=bool)
    def act(self, kind: str, target: str) -> bool:
        """Run one action of the helper; actionDone tells how it went. False when refused."""
        if kind not in ACTIONS or not target or self._command is None or self._stopping:
            return False
        process = QProcess(self)
        args = self._command(kind, target)
        process.setProgram(args[0])
        process.setArguments(args[1:])
        process.finished.connect(lambda *_: self._job_done(process, kind, target))
        self._jobs.append(process)
        process.start()
        return True

    def _job_done(self, process: QProcess, kind: str, target: str) -> None:
        if process in self._jobs:
            self._jobs.remove(process)
        out = bytes(process.readAllStandardOutput()).decode("utf-8", errors="replace")
        result = {"ok": False, "path": "", "error": "failed"}
        for line in out.splitlines():
            try:
                data = json.loads(line)
            except ValueError:
                continue
            if isinstance(data, dict) and "ok" in data:
                result = {"ok": bool(data.get("ok")), "path": str(data.get("path") or ""),
                          "error": str(data.get("error") or "")}
        process.deleteLater()
        self.actionDone.emit(kind, target, result)


class _Space(QRunnable):
    def __init__(self, owner: DriveWatch, raw: list) -> None:
        super().__init__()
        self._owner, self._raw = owner, raw

    def run(self) -> None:
        shown = drives.shown(self._raw)
        # Back to the GUI thread: a queued call through the owner's thread.
        QTimer.singleShot(0, self._owner, lambda: self._owner._spaced(self._raw, shown))
