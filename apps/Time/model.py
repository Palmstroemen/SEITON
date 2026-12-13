"""The time screen (core/Dokumentation/Designdocument Time.md, 5): the time tracking's own
window, opened from its widget in the Headline (apps/Scope/Designdocument Headline.md, 3a).

Now (the active project, the clock, Start/Stop), Entries (one's own rows of a project, newest
first: add, correct, take away), Overview (a project with its children, by period and person,
rounded as set). It works with the person's own rights - not the sandboxed clock - and talks to
the running clock as the Headline does: it reads the clock's view and drops commands.
No Qt here; its window only draws it.
"""

from __future__ import annotations

import getpass
import json
import re
import time as clock_time
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from core import clock_widget as cw
from core import time_buffer as tb
from core import time_pictures as tp
from core import time_log as tl
from core.clock import default_store, rounding_from_settings
from core.clock_sources import active_file, read_active
from core.acl_enforcement import allowed_at
from core.identity import person_for
from core.perspective_session import is_project
from core.settings import Settings

STALE = 60  # seconds: an older view means the clock does not run
MAX_MINUTES = 24 * 60
_START = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def _hours(duration: timedelta) -> str:
    minutes = max(0, int(round(duration.total_seconds() / 60)))
    return f"{minutes // 60}:{minutes % 60:02d}"


def row_of(stretch: tl.Stretch) -> Dict[str, Any]:
    offset = stretch.offset
    return {"day": stretch.day.isoformat(),
            "start": stretch.start.strftime("%H:%M") if stretch.start else "",
            "minutes": int(round(stretch.duration.total_seconds() / 60)),
            "kind": stretch.kind, "note": stretch.note,
            "offset": int(offset.total_seconds() // 60) if offset is not None else None}


def stretch_of(row: Dict[str, Any], kind: Optional[str] = None) -> Optional[tl.Stretch]:
    """A row from the screen as a stretch, or None when it is no sensible one."""
    try:
        day = date.fromisoformat(str(row.get("day")))
        start_text = str(row.get("start") or "")
        start = None
        if start_text:
            match = _START.match(start_text)
            if not match:
                return None
            start = time(int(match.group(1)), int(match.group(2)))
        minutes = row.get("minutes")
        if type(minutes) is not int or not 0 < minutes <= MAX_MINUTES:
            return None
        offset = row.get("offset")
        kind = kind or str(row.get("kind") or "added")
        if kind not in tl.KINDS:
            return None
        return tl.Stretch(day=day, start=start, duration=timedelta(minutes=minutes), kind=kind,
                          note=str(row.get("note") or "").replace("\n", " ")[:200],
                          offset=timedelta(minutes=offset) if type(offset) is int else None)
    except (TypeError, ValueError):
        return None



def _day_of(text: Any, default: date) -> date:
    try:
        return date.fromisoformat(str(text))
    except ValueError:
        return default


def _seconds_of(short: Any) -> int:
    """"2:15" (or "0:15 · gestoppt", the clock's short text) as seconds; 0 without."""
    match = re.match(r"^\s*(\d+):([0-5]\d)", str(short or ""))
    return int(match.group(1)) * 3600 + int(match.group(2)) * 60 if match else 0


def system_face(home: Optional[Path] = None, login: Optional[str] = None,
                accounts: Path = Path("/var/lib/AccountsService/icons")) -> Optional[Path]:
    """The person's picture as the system keeps it (AccountsService, which the login screen
    and the desktop show), else ~/.face; None without one."""
    home = Path(home) if home is not None else Path.home()
    try:
        login = login or getpass.getuser()
    except Exception:
        login = ""
    for candidate in ([accounts / login] if login else []) + [home / ".face", home / ".face.icon"]:
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    return None

class TimeModel:
    def __init__(self, *, active: Optional[Path] = None, widget: Optional[Path] = None,
                 today: Callable[[], date] = date.today, language: str = "de",
                 ledger: Optional[Path] = None, face: Optional[Callable[[], Optional[Path]]] = None,
                 home: Optional[Path] = None, clock_now: Callable[[], float] = clock_time.time) -> None:
        self._active = Path(active) if active is not None else active_file()
        # The clock's ledger: the projects worked on last, to choose from (Z7).
        self._ledger = Path(ledger) if ledger is not None else default_store().with_name("ledger.json")
        self._widget = Path(widget) if widget is not None else cw.folder()
        self._today = today
        self._language = language
        self._face = face if face is not None else system_face
        self._home = Path(home) if home is not None else Path.home()  # where the buffer is found (4.7)
        self._clock_now = clock_now  # the wall clock, for the piece under way

    def today(self) -> date:
        return self._today()

    # --- now ------------------------------------------------------------------------------------

    def active_project(self) -> Optional[Path]:
        project, _person = read_active(self._active)
        return project

    def projects(self) -> List[Dict[str, str]]:
        """The projects to choose from: the active one first, then those worked on last (the
        clock's ledger) that are projects still. Choosing one moves nothing: not the clock, not
        the Headline (Designdocument Time.md, 4.4 and 5)."""
        found: List[Path] = []
        active = self.active_project()
        if active is not None:
            found.append(Path(active))
        for recent in cw.Ledger(self._ledger).recent():
            if recent not in found and is_project(recent):
                found.append(recent)
        return [{"name": path.name, "path": str(path)} for path in found]

    def _person(self, project: Path) -> str:
        return person_for(project)

    def now(self) -> Dict[str, Any]:
        project = self.active_project()
        view = self._clock_view()
        counter = (view or {}).get("counter")
        since = counter.get("since") if isinstance(counter, dict) else None
        face = self._face()
        return {"project": str(project) if project else "", "projectName": project.name if project else "",
                "clockRuns": view is not None, "text": (view or {}).get("text", ""),
                "state": (view or {}).get("state", "calm"), "clock": str((view or {}).get("clock") or ""),
                # How sure the clock is where the time goes (4.8): the dial's colour, and why.
                "light": str((view or {}).get("light") or "grey"),
                "lightText": str((view or {}).get("lightText") or ""),
                # The dial (2026-11-18): today's time as the view says it, and while it counts
                # where it would be naught - the screen counts on to the second from there.
                "todaySeconds": _seconds_of((view or {}).get("short")),
                "since": float(since) if type(since) in (int, float) else 0,
                # Who is counted: the person of the project, with the system's picture.
                "person": self._person(project) if project else "",
                "picture": face.as_uri() if face is not None else ""}

    def _clock_view(self) -> Optional[Dict[str, Any]]:
        path = self._widget / "view.json"
        try:
            if clock_time.time() - path.stat().st_mtime > STALE:
                return None
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def _tell(self, command: str) -> bool:
        folder = self._widget / "commands"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{clock_time.time_ns()}-{command}").write_text("", encoding="utf-8")
        except OSError:
            return False
        return True

    def start(self) -> bool:
        return self._tell("start")

    def stop(self) -> bool:
        return self._tell("stop")

    # --- entries --------------------------------------------------------------------------------

    def _file(self, project: Optional[str]) -> Optional[Path]:
        folder = Path(project) if project else self.active_project()
        if folder is None:
            return None
        return tl.time_file(folder, self._person(folder))

    def entries(self, project: Optional[str] = None) -> List[Dict[str, Any]]:
        """One's own rows of a project (the active one by default), newest first."""
        path = self._file(project)
        if path is None or not allowed_at(path, "read"):
            return []
        stretches = tl.read(path).stretches
        # Newest first: by day, then as written (a row added later, without a beginning, on top).
        ordered = sorted(enumerate(stretches), key=lambda pair: (pair[1].day, pair[0]), reverse=True)
        return [row_of(stretch) for _index, stretch in ordered]

    def unreadable(self, project: Optional[str] = None) -> int:
        """How many rows of one's own file could not be read (left in the file as they are; Z11)."""
        path = self._file(project)
        if path is None or not allowed_at(path, "read"):
            return 0
        return len(tl.read(path).problems)

    def add(self, row: Dict[str, Any], project: Optional[str] = None) -> bool:
        """What was done away from the computer ("Baumarkt, 1½ h")."""
        stretch = stretch_of(row, kind="added")
        path = self._file(project)
        if stretch is None or path is None:
            return False
        if not is_project(path.parents[2]):
            return False  # gone (renamed, in the trash): no ghost folder at the old place
        if not allowed_at(path, "write"):
            return False  # the person's rights, as Scope and the clock's drive ask them (A14)
        tl.add_to_file(path, self._person(path.parents[2]), stretch, language=self._language)
        return True

    def change(self, old: Dict[str, Any], new: Dict[str, Any], project: Optional[str] = None) -> bool:
        before = stretch_of(old)
        # "corrected" is an auto row changed by hand; an added or manual one stays what it is (Z10).
        kind = "corrected" if before is not None and before.kind == "auto" else (before.kind if before else None)
        after = stretch_of(new, kind=kind)
        path = self._file(project)
        return bool(before and after and path) and allowed_at(path, "write") and tl.change(path, before, after)

    def remove(self, row: Dict[str, Any], project: Optional[str] = None) -> bool:
        stretch = stretch_of(row)
        path = self._file(project)
        return bool(stretch and path) and allowed_at(path, "write") and tl.remove(path, stretch)

    # --- overview -------------------------------------------------------------------------------

    def _since(self, period: str) -> Optional[date]:
        today = self._today()
        return {"today": today, "week": today - timedelta(days=today.weekday()),
                "month": today.replace(day=1)}.get(period)

    def overview(self, project: Optional[str] = None, *, period: str = "month",
                 person: Optional[str] = None) -> Dict[str, Any]:
        """A project with its children: sums per project and per person, rounded as set."""
        folder = Path(project) if project else self.active_project()
        if folder is None:
            return {"total": "0:00", "byProject": [], "byPerson": [], "conflicts": 0, "unreadable": 0}
        readable, copies = self._readable(folder)
        entries = tl.only(readable, person=person or None, since=self._since(period))
        rounding = rounding_from_settings(Settings())
        by_project = tl.sums(entries, by="project", rounding=rounding)
        by_person = tl.sums(entries, by="person", rounding=rounding)
        return {
            "total": _hours(tl.total(entries, rounding)),
            # Each with its colour in the pictures (Designdocument Time.md, 5).
            "byProject": [{"name": Path(p).name, "path": str(p), "time": _hours(t), "color": tp.colour_of(Path(p), own=tp.own_colour(Path(p)))}
                          for p, t in by_project.items()],
            "byPerson": [{"name": p, "time": _hours(t)} for p, t in by_person.items()],
            "conflicts": len(copies),
            # Rows that could not be read are not summed: told, not dropped silently (Z11).
            "unreadable": sum(len(tl.read(path).problems) for path in tl.time_files(folder)
                              if allowed_at(path, "read")),
        }

    def _readable(self, folder: Path):
        """The entries of a project with its children the person may read, and the conflict copies."""
        # Only what the person may read (A7): a colleague's file, a hidden subproject is not
        # summed up where Scope does not show it - checked by the file's own ACLs.
        readable = [e for e in tl.collect(folder, children=True)
                    if e.source is None or allowed_at(e.source, "read")]
        # A cloud's conflict copy holds nearly all rows of the original: not counted, only told
        # (in the whole project, its children too) until there is a way to merge (Z2).
        copies = {e.source for e in readable if e.conflict}
        return [e for e in readable if not e.conflict], copies

    # --- the pictures (Designdocument Time.md, 5) ---------------------------------------------

    def _entries(self, project: Optional[str]) -> List[tl.Entry]:
        folder = Path(project) if project else self.active_project()
        return self._readable(folder)[0] if folder is not None else []

    def _colour(self, item: Dict[str, Any]) -> Dict[str, Any]:
        found = self._buffer()
        path = Path(item["path"])
        return dict(item, color=tp.colour_of(path, own=tp.own_colour(path)), buffer=bool(found) and path == found[0],
                    leisure=bool(found) and path == found[1])

    def year(self, project: Optional[str] = None) -> List[Dict[str, Any]]:
        """53 weeks of squares, one per day: the minutes of the project with its children."""
        return tp.year(self._entries(project), self._today())

    def week(self, project: Optional[str], day: str) -> List[Dict[str, Any]]:
        """The week of day, Monday to Sunday: each day's bar, stacked by project."""
        when = _day_of(day, self._today())
        days = tp.week(self._entries(project), when - timedelta(days=when.weekday()))
        return [dict(d, parts=[self._colour(p) for p in d["parts"]]) for d in days]

    def day(self, project: Optional[str], day: str) -> Dict[str, Any]:
        """One day as a ribbon; the buffer's stretches of that day too, wherever it lies, each
        with its row to move it (Designdocument Time.md, 4.7 and 5)."""
        when = _day_of(day, self._today())
        entries = self._entries(project)
        found = self._buffer()
        if found is not None and not any(e.project == found[0] for e in entries):
            person = self._person(found[0])
            entries = entries + [tl.Entry(stretch=s, person=person, project=found[0])
                                 for s in tb.waiting(found[0], person) if s.day == when]
        return self._dressed(tp.day(entries, when), when)

    def today_ribbon(self) -> Dict[str, Any]:
        """Today on Now (2026-12-13): one's own rows in every project worked on lately (the
        clock's ledger), the active one, the buffer and Freizeit - and the piece under way, not
        written yet, from the clock's view."""
        when = self._today()
        projects: List[Path] = []
        found = self._buffer()
        for candidate in [self.active_project(), *cw.Ledger(self._ledger).recent(), *(found or ())]:
            if candidate is not None and Path(candidate) not in projects and is_project(Path(candidate)):
                projects.append(Path(candidate))
        entries: List[tl.Entry] = []
        for project in projects:
            person = self._person(project)
            path = tl.time_file(project, person)
            if not path.is_file() or not allowed_at(path, "read"):
                continue
            entries += [tl.Entry(stretch=s, person=person, project=project)
                        for s in tl.read(path).stretches if s.day == when]
        running = None
        booked = (self._clock_view() or {}).get("booked")
        if isinstance(booked, dict) and isinstance(booked.get("project"), str) and type(booked.get("since")) in (int, float):
            begin = datetime.fromtimestamp(booked["since"])
            minutes = max(0.0, (self._clock_now() - booked["since"]) / 60)
            if begin.date() == when and minutes >= 1:
                running = (Path(booked["project"]), begin.hour * 60 + begin.minute)
                entries.append(tl.Entry(stretch=tl.Stretch(day=when, start=begin.time().replace(second=0, microsecond=0),
                                                           duration=timedelta(minutes=round(minutes)), kind="auto"),
                                        person=self._person(Path(booked["project"])), project=Path(booked["project"])))
        ribbon = self._dressed(tp.day(entries, when), when)
        for item in ribbon["stretches"]:
            item["running"] = running is not None and (Path(item["path"]), item["start"]) == running
        return ribbon

    def _dressed(self, ribbon: Dict[str, Any], when: date) -> Dict[str, Any]:
        """A ribbon with each project's colour, and the buffer's rows to move them."""
        found = self._buffer()
        rows = {}
        if found is not None:
            rows = {(s.start.hour * 60 + s.start.minute if s.start else None, int(round(s.duration.total_seconds() / 60))): s
                    for s in tb.waiting(found[0], self._person(found[0])) if s.day == when}

        def dressed(item):
            item = self._colour(item)
            if item["buffer"]:
                stretch = rows.get((item.get("start"), item["minutes"]))
                if stretch is not None:
                    item["row"] = dict(row_of(stretch), wasActive=tb.was_active(stretch))
            return item
        return dict(ribbon, day=when.isoformat(), stretches=[dressed(s) for s in ribbon["stretches"]],
                    untimed=[dressed(s) for s in ribbon["untimed"]])

    # --- the buffer (Designdocument Time.md, 4.7) ------------------------------------------------

    def _buffer(self):
        """(Puffer, Freizeit) when the buffer is there, else None."""
        found = tb.places(self._home)
        if found is None or not is_project(found[0]):
            return None
        return found

    def buffer(self) -> List[Dict[str, Any]]:
        """What waits in the buffer, oldest first: asked afterwards and gathered, not at the moment."""
        found = self._buffer()
        if found is None:
            return []
        buffer = found[0]
        path = tl.time_file(buffer, self._person(buffer))
        if not allowed_at(path, "read"):
            return []
        return [dict(row_of(stretch), wasActive=tb.was_active(stretch))
                for stretch in tb.waiting(buffer, self._person(buffer))]

    def buffer_choices(self) -> List[Dict[str, str]]:
        """Where buffered time may go: Freizeit first, then the projects to choose from."""
        found = self._buffer()
        if found is None:
            return []
        buffer, leisure = found
        choices = [{"name": leisure.name, "path": str(leisure)}] if is_project(leisure) else []
        return choices + [c for c in self.projects() if Path(c["path"]) not in (buffer, leisure)]

    def move_from_buffer(self, row: Dict[str, Any], target: str) -> bool:
        found = self._buffer()
        stretch = stretch_of(row)
        if found is None or stretch is None or not target:
            return False
        buffer = found[0]
        person = self._person(buffer)
        destination = Path(target)
        if not is_project(destination):
            return False
        to_person = self._person(destination)
        if not (allowed_at(tl.time_file(buffer, person), "write")
                and allowed_at(tl.time_file(destination, to_person), "write")):
            return False
        return tb.move(buffer, person, stretch, destination, language=self._language, to_person=to_person)

    def move_many_from_buffer(self, rows: List[Dict[str, Any]], target: str) -> int:
        """Several rows at once into one project (or Freizeit); how many moved."""
        return sum(1 for row in rows if isinstance(row, dict) and self.move_from_buffer(row, target))
