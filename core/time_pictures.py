# time_pictures.py - the pictures of the time screen's overview ("Designdocument Time.md", 5)
#
# A year as squares (one per day, the darker the more hours, as GitHub shows contributions), a
# week as bars (one per day, stacked by project), a day as a ribbon (the stretches on a time line,
# coloured by project). Only the numbers: the time screen draws them (apps/Time/Pictures.qml).

from __future__ import annotations

import hashlib
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from core import time_log as tl
from core.brand import META_DIR

WEEKS = 53
# The quiet colours of the SEITON logo (assets/brand/seiton-icon.svg) and two between them: a
# project without a colour of its own keeps one of these, the same each time.
PALETTE = ("#a4ddff", "#b2e3bb", "#ebd19c", "#dfc8fd", "#f2b8a2", "#9fd6cf", "#c9d39a", "#c8b6e2")
DAY_FROM, DAY_TO = 8 * 60, 18 * 60  # an empty day: the working hours
SHORTEST_DAY = 8 * 60


_HEX = re.compile(r"(#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3})\b")


def own_colour(project: Path) -> Optional[str]:
    """The colour a project was given in Scope (.seiton/Color.md, else .seiton/Project.md), as
    Scope reads it; not a parent's: in a stacked bar each project keeps one of its own."""
    for name in ("Color.md", "Project.md"):
        try:
            match = _HEX.search((Path(project) / META_DIR / name).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            continue
        if match:
            return match.group(1)
    return None


def colour_of(project: Path, own: Optional[str] = None) -> str:
    """A project's own colour, else one of the palette by its path (the same each time)."""
    if own:
        return own
    digest = hashlib.sha1(str(project).encode("utf-8")).digest()
    return PALETTE[digest[0] % len(PALETTE)]


def _minutes(duration: timedelta) -> int:
    return int(round(duration.total_seconds() / 60))


def year(entries: Iterable[tl.Entry], today: date) -> List[Dict[str, Any]]:
    """53 weeks of days, Monday to Sunday, ending with this week: the minutes of each day,
    its place in the grid (week, weekday) and whether it is still to come."""
    first = today - timedelta(days=today.weekday()) - timedelta(weeks=WEEKS - 1)
    totals: Dict[date, int] = {}
    for entry in entries:
        totals[entry.stretch.day] = totals.get(entry.stretch.day, 0) + _minutes(entry.stretch.duration)
    days = []
    for index in range(WEEKS * 7):
        day = first + timedelta(days=index)
        days.append({"day": day.isoformat(), "week": index // 7, "weekday": index % 7,
                     "minutes": totals.get(day, 0), "future": day > today})
    return days


def week(entries: Iterable[tl.Entry], monday: date) -> List[Dict[str, Any]]:
    """Seven days from monday: each day's minutes, and its parts by project (largest first)."""
    by_day: Dict[date, Dict[Path, int]] = {monday + timedelta(days=i): {} for i in range(7)}
    for entry in entries:
        parts = by_day.get(entry.stretch.day)
        if parts is not None:
            parts[entry.project] = parts.get(entry.project, 0) + _minutes(entry.stretch.duration)
    result = []
    for day, parts in by_day.items():
        ordered = sorted(parts.items(), key=lambda item: (-item[1], str(item[0])))
        result.append({"day": day.isoformat(), "minutes": sum(parts.values()),
                       "parts": [{"path": str(p), "name": p.name, "minutes": m} for p, m in ordered]})
    return result


def day(entries: Iterable[tl.Entry], when: date) -> Dict[str, Any]:
    """One day as a ribbon: the stretches with a beginning (minutes after midnight, cut at
    midnight), those without, and the hours to show - whole hours around them, at least eight."""
    stretches, untimed = [], []
    for entry in entries:
        stretch = entry.stretch
        if stretch.day != when:
            continue
        item = {"path": str(entry.project), "name": entry.project.name, "kind": stretch.kind,
                "note": stretch.note, "minutes": _minutes(stretch.duration), "person": entry.person}
        if stretch.start is None:
            untimed.append(item)
            continue
        start = stretch.start.hour * 60 + stretch.start.minute
        item.update(start=start, minutes=min(item["minutes"], 24 * 60 - start))
        stretches.append(item)
    stretches.sort(key=lambda s: s["start"])
    if not stretches:
        return {"stretches": [], "untimed": untimed, "from": DAY_FROM, "to": DAY_TO}
    begin = min(s["start"] for s in stretches) // 60 * 60
    end = min(24 * 60, -(-max(s["start"] + s["minutes"] for s in stretches) // 60) * 60)
    if end - begin < SHORTEST_DAY:
        end = min(24 * 60, begin + SHORTEST_DAY)
        begin = max(0, end - SHORTEST_DAY)
    return {"stretches": stretches, "untimed": untimed, "from": begin, "to": end}
