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
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from core import time_log
from core.project import ProjectFinder

NOTE = "aus Claude-Protokollen, geschätzt"
REGIVEN_NOTE = "nach Claude-Spuren, vorher {project}"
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


def _prompt_of(line: str) -> Optional[Tuple[str, Prompt]]:
    """(uuid, prompt) when the line is one of the person's own prompts."""
    # Cheap first look: most lines are tool results and requests, some very long.
    if '"type":"user"' not in line and '"type": "user"' not in line:
        return None
    try:
        record = json.loads(line)
    except ValueError:
        return None
    if not isinstance(record, dict) or not _is_own_prompt(record):
        return None
    uuid, stamp, cwd = record.get("uuid"), record.get("timestamp"), record.get("cwd")
    if not uuid or not stamp or not cwd:
        return None
    try:
        at = datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).astimezone()
    except ValueError:
        return None
    return str(uuid), Prompt(at, Path(cwd))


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
                found = _prompt_of(line)
                if found is None or found[0] in seen:
                    continue
                seen.add(found[0])
                prompts.append(found[1])
    prompts.sort(key=lambda p: p.at)
    return prompts


class ClaudeWatch:
    """The newest own prompt, watched live (4.6): each poll reads only what came at the end of
    the transcripts since the last one. A transcript met first is read from its last TAIL bytes,
    and not at all when untouched for longer than the hold time - they are gigabytes."""
    TAIL = 256 * 1024

    def __init__(self, root: Path = CLAUDE_ROOT, hold: timedelta = HOLD) -> None:
        self.root = Path(root)
        self.hold = hold
        self.latest: Optional[Prompt] = None
        self._offsets: Dict[Path, int] = {}

    def poll(self, now: datetime) -> Optional[Prompt]:
        for path in self.root.glob("*/*.jsonl"):
            try:
                stat = path.stat()
            except OSError:
                continue
            offset = self._offsets.get(path)
            if offset is None or stat.st_size < offset:  # met first, or written anew
                if datetime.fromtimestamp(stat.st_mtime).astimezone() < now - self.hold:
                    self._offsets[path] = stat.st_size
                    continue
                offset = max(0, stat.st_size - self.TAIL)
                self._offsets[path] = offset
                if offset:
                    offset = self._after_line(path, offset)
                    self._offsets[path] = offset
            if stat.st_size > offset:
                self._read(path, offset)
        return self.latest

    def _after_line(self, path: Path, offset: int) -> int:
        """Where the first whole line after offset begins (a tail starts mid-line)."""
        try:
            with path.open("rb") as handle:
                handle.seek(offset)
                handle.readline()
                return handle.tell()
        except OSError:
            return offset

    def _read(self, path: Path, offset: int) -> None:
        try:
            with path.open("rb") as handle:
                handle.seek(offset)
                data = handle.read()
        except OSError:
            return
        whole = data.rfind(b"\n") + 1  # a line still being written waits for the next poll
        if not whole:
            return
        self._offsets[path] = offset + whole
        for raw in data[:whole].splitlines():
            found = _prompt_of(raw.decode("utf-8", errors="replace"))
            if found is not None and (self.latest is None or found[1].at > self.latest.at):
                self.latest = found[1]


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


# --- giving the clock's minutes anew --------------------------------------------------------

@dataclass(frozen=True)
class Regiven:
    """A clock row of the source project and what takes its place: (project, stretch) in order;
    the parts still in the source keep their kind, the others are `corrected`."""
    source: Path
    person: str
    old: time_log.Stretch
    parts: List[Tuple[Path, time_log.Stretch]]
    persons: Dict[Path, str] = field(default_factory=dict)  # whose file in each other project


def regive(prompts: Sequence[Prompt], source: Path, *, person_of: Callable[[Path], str],
           hold: timedelta = HOLD, moved: Mapping[Path, Path] = {},
           since: Optional[date] = None, until: Optional[date] = None,
           kinds: Tuple[str, ...] = ("auto",)) -> List[Regiven]:
    """The clock counted into `source` (the active project) while the traces say the person
    worked elsewhere: each counted minute goes to the project of the trace piece around its
    middle (the same pieces as in adding the past), a minute without one stays (4.6, rule 3).
    Only the clock's own rows (`kinds`); a row started by hand stays as it is. Rows where
    nothing moves are not listed, so giving anew a second time finds nothing."""
    source = Path(source)
    person = person_of(source)
    try:
        path = time_log.time_file(source, person)
    except ValueError:
        return []
    if not path.is_file():
        return []
    by_folder: Dict[Path, Optional[Path]] = {}
    spans = []
    for start, length, folder in pieces(prompts, hold=hold):
        if folder not in by_folder:
            by_folder[folder] = project_for(folder, moved=moved)
        if by_folder[folder] is not None:
            spans.append((start, start + length, by_folder[folder]))
    result: List[Regiven] = []
    for old in time_log.read(path).stretches:
        if old.start is None or old.kind not in kinds:
            continue
        if (since and old.day < since) or (until and old.day > until):
            continue
        begin = datetime.combine(old.day, old.start)
        begin = begin.replace(tzinfo=timezone(old.offset)) if old.offset is not None else begin.astimezone()
        minutes = int(old.duration.total_seconds() // 60)
        owners = []
        for minute in range(minutes):
            middle = begin + timedelta(minutes=minute, seconds=30)
            owner = next((project for s_start, s_end, project in spans if s_start <= middle < s_end), source)
            owners.append(owner)
        if all(owner == source for owner in owners):
            continue
        parts: List[Tuple[Path, time_log.Stretch]] = []
        first = 0
        for minute in range(1, minutes + 1):
            if minute < minutes and owners[minute] == owners[first]:
                continue
            owner = owners[first]
            at = (datetime.combine(old.day, old.start) + timedelta(minutes=first)).time()
            if owner == source:
                stretch = replace(old, start=at, duration=timedelta(minutes=minute - first))
            else:
                stretch = replace(old, start=at, duration=timedelta(minutes=minute - first),
                                  kind="corrected", note=REGIVEN_NOTE.format(project=source.name))
            parts.append((owner, stretch))
            first = minute
        persons = {project: person_of(project) for project, _s in parts if project != source}
        result.append(Regiven(source, person, old, parts, persons))
    return result


def write_regiven(plan: Sequence[Regiven], *, language: str) -> List[Path]:
    """Put each row's parts in place: those of the source where the row stood, the others at
    the end of the person's file in their project. The files written."""
    written: List[Path] = []
    for item in plan:
        path = time_log.time_file(item.source, item.person)
        kept = [stretch for project, stretch in item.parts if project == item.source]
        if not time_log.replace_rows(path, item.old, kept):
            continue  # the row changed meanwhile: leave it
        if path not in written:
            written.append(path)
        for project, stretch in item.parts:
            if project == item.source:
                continue
            other = time_log.add(project, item.persons[project], stretch, language=language,
                                 join=False)  # the minute between may be the source's
            if other not in written:
                written.append(other)
    return written
