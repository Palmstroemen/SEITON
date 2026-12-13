# trace_report.py - the Headline tells the clock where the person wrote last (Claude)
#
# See "Designdocument Time.md", 4.6. The clock in its sandbox sees neither the transcripts nor the
# projects; the Headline runs in the session all day. Each beat it looks at what came at the end
# of the Claude transcripts (core.time_traces.ClaudeWatch: only the time and folder of the newest
# own prompt, never its text), finds the nearest project and its person, and writes that beside
# the active project (core.clock_sources.write_trace). Anew each beat - a Headline that is gone is
# then no longer believed - and taken away at its end. The active project is not touched.

from __future__ import annotations

import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QObject, QTimer

from core.clock_sources import write_trace
from core.time_traces import ClaudeWatch, project_for

logger = logging.getLogger(__name__)
BEAT = 15_000  # milliseconds, as often as the clock steps


def _person_for(project: Path) -> str:
    from core.identity import person_for
    return person_for(project)


class TraceReport(QObject):
    def __init__(self, place: Path, watch, now: Callable[[], float] = time.time,
                 person_of: Callable[[Path], str] = _person_for) -> None:
        super().__init__()
        self.place = Path(place)
        self.watch = watch
        self.now = now
        self.person_of = person_of
        self._timer: Optional[QTimer] = None

    @classmethod
    def start(cls, place: Path, root: Optional[Path] = None) -> "TraceReport":
        report = cls(place, ClaudeWatch(root) if root is not None else ClaudeWatch())
        report.beat()
        report._timer = QTimer(report)
        report._timer.timeout.connect(report.beat)
        report._timer.start(BEAT)
        return report

    def beat(self) -> None:
        now = self.now()
        try:
            prompt = self.watch.poll(datetime.fromtimestamp(now).astimezone())
            if prompt is None:
                return
            project = project_for(prompt.folder)
            person = self.person_of(project) if project is not None else ""
            write_trace(self.place, project, person, at=prompt.at.timestamp(), now=now)
        except Exception:  # the Headline must go on; the clock then books to the active project
            logger.exception("trace_report.beat failed")

    def stop(self) -> None:
        if self._timer is not None:
            self._timer.stop()
        try:
            self.place.unlink()
        except OSError:
            pass
