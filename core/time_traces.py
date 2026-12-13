"""Traces of work: which project a person worked on, from what tools left behind
(Designdocument Time.md, 4.6 and 4.9).

First the Claude transcripts (`~/.claude/projects/*/*.jsonl`): every prompt the person typed
stands there with its time and working folder. Only those two are read, never the text.

Adding the past: the time between two prompts goes to the project of the second (there one
read the answer and wrote), at most the hold time; more was a pause, a video, something else.
One row per day and project, kind `added` (`nachgetragen`), without From. What the person's time files
already hold with a From (the clock's stretches) is left out: those minutes are counted, and
are given anew in a step of their own.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from core import time_log
from core.project import ProjectFinder

NOTE = "aus Claude-Protokollen, geschätzt"
HOLD = timedelta(minutes=5)
CLAUDE_ROOT = Path.home() / ".claude" / "projects"
_MINUTE = timedelta(minutes=1)


@dataclass(frozen=True)
class Prompt:
    at: datetime  # aware
    folder: Path


# --- reading the transcripts ----------------------------------------------------------------

def _is_own_prompt(record: dict) -> bool:
    if record.get("type") != "user" or record.get("isSidechain"):
        return False
    if record.get("isMeta") or record.get("isCompactSummary"):
        return False
    origin = record.get("origin")
    if isinstance(origin, dict) and origin.get("kind") not in (None, "human"):
        return False  # a message from another session, a notification
    content = (record.get("message") or {}).get("content")
    if isinstance(content, str):
        return True
    if isinstance(content, list):
        return not any(isinstance(part, dict) and part.get("type") == "tool_result"
                       for part in content)
    return False


def claude_prompts(root: Path = CLAUDE_ROOT) -> List[Prompt]:
    """The person's own prompts in all transcripts below root, each once, oldest first."""
    seen = set()
    prompts: List[Prompt] = []
    for path in sorted(Path(root).glob("*/*.jsonl")):
        try:
            handle = path.open(encoding="utf-8", errors="replace")
        except OSError:
            continue
        with handle:
            for line in handle:
                # Cheap first look: most lines are tool results and requests, some very long.
                if '"type":"user"' not in line and '"type": "user"' not in line:
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(record, dict) or not _is_own_prompt(record):
                    continue
                uuid, stamp, cwd = record.get("uuid"), record.get("timestamp"), record.get("cwd")
                if not uuid or not stamp or not cwd or uuid in seen:
                    continue
                try:
                    at = datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).astimezone()
                except ValueError:
                    continue
                seen.add(uuid)
                prompts.append(Prompt(at, Path(cwd)))
    prompts.sort(key=lambda p: p.at)
    return prompts


# --- from prompts to pieces of time ---------------------------------------------------------

def pieces(prompts: Sequence[Prompt], *, hold: timedelta = HOLD) -> List[Tuple[datetime, timedelta, Path]]:
    """(start, length, folder): the time before each prompt, at most hold, since the one before."""
    if hold <= timedelta(0):
        raise ValueError("the hold time must be more than nothing")
    ordered = sorted(prompts, key=lambda p: p.at)
    result = []
    for before, prompt in zip(ordered, ordered[1:]):
        length = min(prompt.at - before.at, hold)
        if length > timedelta(0):
            result.append((prompt.at - length, length, prompt.folder))
    return result


# --- folders and projects -------------------------------------------------------------------

def _follow(folder: Path, moved: Mapping[Path, Path]) -> Path:
    for old, new in moved.items():
        try:
            rest = folder.relative_to(old)
        except ValueError:
            continue
        return Path(new) / rest
    return folder


def project_for(folder: Path, *, moved: Mapping[Path, Path] = {}) -> Optional[Path]:
    """The nearest project above folder (a folder that moved is followed first); None outside
    all projects. A folder that is gone gives None, not the project it used to lie in."""
    original = Path(folder)
    folder = _follow(original, moved)
    if folder == original:
        return ProjectFinder.find_nearest(folder) if folder.exists() else None
    # Moved: what lay below may be gone since; the nearest folder still there decides.
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent
    return ProjectFinder.find_nearest(folder)


# --- the plan -------------------------------------------------------------------------------

@dataclass(frozen=True)
class Row:
    project: Path
    person: str
    stretch: time_log.Stretch

    @property
    def day(self) -> date:
        return self.stretch.day

    @property
    def duration(self) -> timedelta:
        return self.stretch.duration


@dataclass
class Plan:
    rows: List[Row] = field(default_factory=list)
    counted_already: timedelta = timedelta(0)  # in stretches the files hold already
    added_already: List[Tuple[Path, date]] = field(default_factory=list)  # added from traces before
    without_project: Dict[Path, timedelta] = field(default_factory=dict)


def _busy(projects: Iterable[Path], person_of: Callable[[Path], str]) -> List[Tuple[datetime, datetime]]:
    """The stretches with a From in the person's files: the clock's and those added with a time."""
    spans = []
    for project in projects:
        try:
            path = time_log.time_file(project, person_of(project))
        except ValueError:
            continue
        if not path.is_file():
            continue
        for stretch in time_log.read(path).stretches:
            if stretch.start is None:
                continue
            begin = datetime.combine(stretch.day, stretch.start).astimezone()
            spans.append((begin, begin + stretch.duration))
    return sorted(spans)


def _without(start: datetime, end: datetime, busy: Sequence[Tuple[datetime, datetime]]):
    """[start, end) less the busy spans: the free parts and the length taken away."""
    free, taken = [(start, end)], timedelta(0)
    for b_start, b_end in busy:
        if b_end <= start or b_start >= end:
            continue
        next_free = []
        for f_start, f_end in free:
            if b_end <= f_start or b_start >= f_end:
                next_free.append((f_start, f_end))
                continue
            taken += min(f_end, b_end) - max(f_start, b_start)
            if f_start < b_start:
                next_free.append((f_start, b_start))
            if b_end < f_end:
                next_free.append((b_end, f_end))
        free = next_free
    return free, taken


def _added_days(project: Path, person: str) -> set:
    try:
        path = time_log.time_file(project, person)
    except ValueError:
        return set()
    if not path.is_file():
        return set()
    return {s.day for s in time_log.read(path).stretches if s.note == NOTE}


def plan(prompts: Sequence[Prompt], *, person_of: Callable[[Path], str], hold: timedelta = HOLD,
         moved: Mapping[Path, Path] = {}, also: Iterable[Path] = (),
         since: Optional[date] = None, until: Optional[date] = None) -> Plan:
    """What adding the past would write. `also`: projects whose files are read for stretches
    already counted although no prompt was made there (where the clock counted)."""
    result = Plan()
    by_folder: Dict[Path, Optional[Path]] = {}
    sums: Dict[Tuple[Path, date], timedelta] = defaultdict(timedelta)
    pending = []
    for start, length, folder in pieces(prompts, hold=hold):
        if folder not in by_folder:
            by_folder[folder] = project_for(folder, moved=moved)
        pending.append((start, length, folder, by_folder[folder]))
    projects = {p for p in by_folder.values() if p is not None} | {Path(p) for p in also}
    busy = _busy(projects, person_of)
    for start, length, folder, project in pending:
        day = start.date()
        if (since and day < since) or (until and day > until):
            continue
        if project is None:
            result.without_project[folder] = result.without_project.get(folder, timedelta(0)) + length
            continue
        free, taken = _without(start, start + length, busy)
        result.counted_already += taken
        for f_start, f_end in free:
            for part in time_log.split_days(f_start, f_end - f_start, kind="added"):
                sums[(project, part.day)] += part.duration
    persons = {project: person_of(project) for project in projects}
    added = {project: _added_days(project, persons[project]) for project in projects}
    for (project, day), duration in sorted(sums.items(), key=lambda item: (item[0][1], str(item[0][0]))):
        if day in added[project]:
            result.added_already.append((project, day))
            continue
        minutes = int(duration.total_seconds() // 60)  # under a minute is a glance, not time (4.2)
        if minutes < 1:
            continue
        stretch = time_log.Stretch(day=day, start=None, duration=timedelta(minutes=minutes),
                                   kind="added", note=NOTE)
        result.rows.append(Row(project, persons[project], stretch))
    return result


# --- writing --------------------------------------------------------------------------------

def write(plan: Plan, *, language: str) -> List[Path]:
    """Add the plan's rows to the persons' time files, oldest first; the files written.
    Each row goes to its nearest project only: a parent shows it by collecting its children
    (time_log.collect), so nothing is written twice. Writing again adds nothing, the days
    already added are known by their note."""
    written: List[Path] = []
    for row in sorted(plan.rows, key=lambda r: (str(r.project), r.day)):
        path = time_log.add(row.project, row.person, row.stretch, language=language)
        if path not in written:
            written.append(path)
    return written
