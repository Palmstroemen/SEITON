# caps_watch.py - the dead man's key: Caps Lock twice means "I work here" (2026-12-13)
#
# See core/caps_lock.py and "Designdocument Time.md", 4.7. The Headline runs in the session all
# day; it looks at the Caps Lock lamp often (a quick double press lasts a few tenths of a second)
# and at a double press drops "here" into the clock's commands, as the time screen drops Start and
# Stop. The clock takes it as a sign of work in the active project. pressed: the stopwatch flashes.

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Callable, List, Optional

from PySide6.QtCore import QObject, QTimer, Signal

from core import caps_lock as cl

logger = logging.getLogger(__name__)
LOOK = 40  # milliseconds between looks at the lamp


class CapsWatch(QObject):
    pressed = Signal()

    def __init__(self, lamps: List[Path], clock_folder: Path, now: Callable[[], float] = time.monotonic) -> None:
        super().__init__()
        self.lamps = list(lamps)
        self.clock_folder = Path(clock_folder)
        self.now = now
        self.press = cl.DoublePress()
        self._timer: Optional[QTimer] = None

    @classmethod
    def start(cls, clock_folder: Path, root: Path = cl.LEDS) -> Optional["CapsWatch"]:
        """Watching, or None where no Caps Lock lamp can be read."""
        lamps = cl.lamps(root)
        if cl.is_on(lamps) is None:
            return None
        watch = cls(lamps, clock_folder)
        watch.look()
        watch._timer = QTimer(watch)
        watch._timer.timeout.connect(watch.look)
        watch._timer.start(LOOK)
        return watch

    def look(self) -> None:
        on = cl.is_on(self.lamps)
        if on is None or not self.press.feed(on, self.now()):
            return
        try:
            folder = self.clock_folder / "commands"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{time.time_ns()}-here").write_text("", encoding="utf-8")
        except OSError:
            logger.exception("caps_watch: could not tell the clock")
            return
        self.pressed.emit()

    def stop(self) -> None:
        if self._timer is not None:
            self._timer.stop()
