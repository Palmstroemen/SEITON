"""The settings of SEITON's programs in one file (apps/Scope/Designdocument Setup.md).

Scope writes them on its back; SunTree reads them each time it appears. Every setting has a
kind, a default and its allowed values in one place; anything else - a value out of range, of
the wrong kind, a key unknown - falls back to the default, as the file can be edited by hand.
"""

import configparser
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from core.brand import CONFIG_DIR, config_dir

# "Group/name": (kind, default, allowed: (low, high) for numbers, a set for text, None)
SETTINGS: Dict[str, Tuple[type, Any, Any]] = {
    "General/darkTheme": (bool, True, None),
    "General/language": (str, "de", {"de", "en"}),
    # How pale embryos (template folders not born yet) are, in Scope and SunTree alike.
    "General/embryoOpacity": (float, 0.4, (0.1, 0.9)),
    # The badges (€, §, ...) on suggested SEITON folders: their own paleness, half way by default.
    "General/embryoBadgeOpacity": (float, 0.7, (0.1, 1.0)),
    # Notes (.md) open in PostFix, the editor of the workshop; off: Obsidian or the system's editor.
    "General/postFix": (bool, True, None),
    # Ask before folders are moved by a drag (Scope, the Headline); off by default - deleting
    # folders always asks (decided 2026-11-18).
    "General/askBeforeMove": (bool, False, None),
    # The time tracking (core/Dokumentation/Designdocument Time.md): the pause limit in minutes,
    # resuming at the next input, the dead man's button while a video runs, and how the sums
    # are rounded (never the file).
    "Time/pauseMinutes": (float, 5.0, (1.0, 60.0)),
    "Time/autoResume": (bool, True, None),
    "Time/deadMan": (bool, True, None),
    "Time/roundStep": (str, "0", {"0", "5", "10", "15", "30"}),
    "Time/roundMode": (str, "up", {"up", "nearest"}),
    "Time/roundPer": (str, "stretch", {"stretch", "day"}),
    # Beside the projects worked on last (the Headline's panel): the time in all, this week, today.
    "Time/recentShows": (str, "total", {"total", "week", "today"}),
    # How long the active project holds after the last sign of work in it, then the minutes go
    # to the buffer (Designdocument Time.md, 4.7; decided 2026-12-13: 15 minutes); 0: forever.
    "Time/activeHoldMinutes": (float, 15.0, (0.0, 240.0)),
    # Scope's two rows (the projects, the SEITON folders); views of their own are to come.
    "Scope/projectsRow": (bool, False, None),  # off by default: suggestions show only on the left
    "Scope/templatesRow": (bool, True, None),
    # How both rows show themselves: the path bar, the preview of a folder's contents, its
    # background (they were per row in its display menu).
    "Scope/pathBar": (bool, True, None),
    "Scope/preview": (bool, True, None),
    "Scope/previewBackground": (bool, False, None),
    # The rest of the display menus: suggested SEITON folders and hidden folders shown, the folder
    # style of each row, the preview's behaviour (reopening at once, its timing).
    "Scope/showSuggestions": (bool, True, None),
    "Scope/showHidden": (bool, False, None),
    "Scope/templatesStyle": (str, "smallIcon", {"text", "smallIcon", "largeIcon"}),
    "Scope/projectsStyle": (str, "text", {"text", "smallIcon", "largeIcon"}),
    "Scope/instantReopen": (bool, True, None),
    "Scope/previewTuning": (str, "balanced", {"soft", "balanced", "aggressive"}),
    # The Headline at the top edge (apps/Scope/Designdocument Headline.md, 1): always there, keeping
    # its room, or hiding itself until the pointer touches the edge.
    # Where it lives: a line at the top edge, or a panel from the taskbar (as the start menu).
    "Headline/place": (str, "top", {"top", "taskbar", "both"}),  # both: the line and the button (2026-12-13)
    "Headline/dock": (str, "hide", {"keep", "hide"}),  # hide: slides in at the top (2026-11-18)
    # How many projects worked on last the panel offers (2026-12-13; 0: none).
    "Headline/recentCount": (str, "4", {"0", "3", "4", "5", "6", "7", "8", "9", "10"}),
    # SunTree's crown (examples/SunTree/Designdocument Krone.md, 5); line and radius as shares of R.
    "SunTree/lineT": (float, 0.7, (0.5, 0.85)),
    "SunTree/inner": (float, 0.2, (0.1, 0.35)),
    "SunTree/enter": (float, 0.75, (0.6, 0.95)),
    "SunTree/leave": (float, 0.25, (0.05, 0.45)),
    "SunTree/lens": (float, 2.2, (0.0, 5.0)),
    "SunTree/softness": (float, 10.0, (2.0, 30.0)),
    "SunTree/edge": (float, 0.08, (0.02, 0.2)),
}


def settings_path() -> Path:
    return config_dir() / f"{CONFIG_DIR}.conf"


def _checked(key: str, value: Any) -> Optional[Any]:
    """value as the setting's kind, or None when it is not one of its allowed values."""
    if key not in SETTINGS:
        return None
    kind, _default, allowed = SETTINGS[key]
    try:
        if kind is bool:
            if isinstance(value, str):
                lowered = value.strip().lower()
                if lowered not in {"true", "false"}:
                    return None
                value = lowered == "true"
            elif not isinstance(value, bool):
                return None
        elif kind is float:
            if isinstance(value, bool):
                return None
            value = float(value)
            if not (allowed[0] <= value <= allowed[1]):
                return None
        else:
            value = str(value)
            if allowed is not None and value not in allowed:
                return None
    except (TypeError, ValueError):
        return None
    return value


class Settings:
    """Read on creation; set() writes the file at once (another program may read it next)."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path) if path else settings_path()
        self._read()

    def _read(self) -> None:
        self._parser = configparser.ConfigParser(interpolation=None)
        self._parser.optionxform = str  # keep "lineT", not "linet"
        try:
            self._parser.read(self.path, encoding="utf-8")
        except (configparser.Error, OSError):
            self._parser = configparser.ConfigParser(interpolation=None)
            self._parser.optionxform = str

    def default(self, key: str) -> Any:
        return SETTINGS[key][1]

    def limits(self, key: str) -> Any:
        return SETTINGS[key][2]

    def get(self, key: str) -> Any:
        group, _, name = key.partition("/")
        raw = self._parser.get(group, name, fallback=None)
        value = _checked(key, raw) if raw is not None else None
        return self.default(key) if value is None else value

    def group(self, group: str) -> Dict[str, Any]:
        return {key.partition("/")[2]: self.get(key) for key in SETTINGS if key.startswith(group + "/")}

    def set(self, key: str, value: Any) -> bool:
        value = _checked(key, value)
        if value is None:
            return False
        group, _, name = key.partition("/")
        # Read anew first: another program (the Headline, the time screen) may have changed the
        # file since; writing this instance's old state back would undo that (P3).
        self._read()
        if not self._parser.has_section(group):
            self._parser.add_section(group)
        self._parser.set(group, name, str(value).lower() if isinstance(value, bool) else str(value))
        self._write()
        return True

    def reset(self, key: str) -> None:
        group, _, name = key.partition("/")
        self._read()  # as in set()
        if self._parser.has_option(group, name):
            self._parser.remove_option(group, name)
            self._write()

    def _write(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".conf.tmp")
        with tmp.open("w", encoding="utf-8") as handle:
            self._parser.write(handle)
        tmp.replace(self.path)  # whole or not at all: SunTree may read it any moment
