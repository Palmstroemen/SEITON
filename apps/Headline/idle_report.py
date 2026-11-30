# idle_report.py - the Headline tells the clock since when no input came (Wayland)
#
# See "Designdocument Time.md", 4.2. Under Wayland the clock, in its sandbox and without a
# window, cannot ask; the compositor tells a Wayland client "idled" after IDLE_AFTER seconds
# without input and "resumed" at the next (core/wayland_idle.py). The Headline runs in the
# session all day: it listens and writes the file beside the active project
# (core.clock_sources.write_idle), anew every minute - a Headline that is gone is then no longer
# believed - and takes it away at its end.

from __future__ import annotations

import time
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QObject, QSocketNotifier, QTimer

from core.clock_sources import write_idle
from core.wayland_idle import IdleNotifier

IDLE_AFTER = 60  # seconds without input before the compositor says "idled"
BEAT = 60_000  # milliseconds between two writes while nothing changes


class IdleReport(QObject):
    def __init__(self, place: Path, now: Callable[[], float]) -> None:
        super().__init__()
        self.place = Path(place)
        self.now = now
        self.since: Optional[float] = None
        self.notifier = None
        self._reader: Optional[QSocketNotifier] = None
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.beat)

    @classmethod
    def start(cls, place: Path, connect: Callable = IdleNotifier.connect,
              now: Callable[[], float] = time.time) -> Optional["IdleReport"]:
        """None where the compositor does not tell it (X11, no protocol): then nothing is
        written and the clock asks the desktop itself."""
        report = cls(place, now)
        notifier = connect(IDLE_AFTER, on_idle=report._idled, on_resume=report._resumed)
        if notifier is None:
            return None
        report.notifier = notifier
        report._reader = QSocketNotifier(notifier.fileno(), QSocketNotifier.Type.Read, report)
        report._reader.activated.connect(report._read)
        report.beat()
        report._timer.start(BEAT)
        return report

    def _idled(self) -> None:
        self.since = self.now() - IDLE_AFTER  # the last input was IDLE_AFTER ago
        self.beat()

    def _resumed(self) -> None:
        self.since = None
        self.beat()

    def _read(self) -> None:
        if self.notifier is not None and not self.notifier.dispatch():
            self.stop()  # the compositor went away: the clock falls back to the desktop's sources

    def beat(self) -> None:
        try:
            write_idle(self.place, self.since, self.now())
        except OSError:
            pass

    def stop(self) -> None:
        self._timer.stop()
        if self._reader is not None:
            self._reader.setEnabled(False)
            self._reader = None
        if self.notifier is not None:
            self.notifier.close()
            self.notifier = None
        try:
            self.place.unlink()
        except OSError:
            pass
