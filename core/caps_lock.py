# caps_lock.py - the dead man's key: Caps Lock pressed twice ("Designdocument Time.md", 4.7)
#
# "I work here": a sign of work in the active project, without a window and without a click.
# No program may read another window's keys (under Wayland not at all), but the kernel shows the
# Caps Lock lamp as a file everybody may read (/sys/class/leds/<input>::capslock/brightness).
# Two turns of it within a second are the double press; after it Caps Lock is as it was. The
# Headline watches it (apps/Headline/caps_watch.py) and tells the clock.

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Sequence

LEDS = Path("/sys/class/leds")
WINDOW = 1.0  # seconds: two turns within it are a double press


def lamps(root: Path = LEDS) -> List[Path]:
    """The Caps Lock lamps of the keyboards the kernel knows (one per keyboard)."""
    try:
        return sorted(p / "brightness" for p in Path(root).iterdir()
                      if p.name.endswith("::capslock") and (p / "brightness").is_file())
    except OSError:
        return []


def is_on(paths: Sequence[Path]) -> Optional[bool]:
    """Whether Caps Lock is on (any lamp lit); None when no lamp can be read."""
    seen = False
    for path in paths:
        try:
            value = Path(path).read_text().strip()
        except OSError:
            continue
        seen = True
        if value not in ("", "0"):
            return True
    return False if seen else None


class DoublePress:
    """Fed the lamp's state over time; True once for each two turns within the window."""

    def __init__(self, window: float = WINDOW) -> None:
        self.window = window
        self._state: Optional[bool] = None
        self._first: Optional[float] = None  # when the pair's first turn came

    def feed(self, on: bool, now: float) -> bool:
        if self._state is None or on == self._state:
            self._state = on
            return False
        self._state = on
        if self._first is not None and now - self._first <= self.window:
            self._first = None
            return True
        self._first = now
        return False
