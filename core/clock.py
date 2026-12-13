# clock.py - the clock of the time tracking: when a stretch begins and ends
#
# See "Designdocument Time.md", section 4. The clock counts while one works in the active
# project. It is told the time, the idle time (how long no input came) and whether a program
# keeps the screensaver away (a video); it does not watch the system itself, so it runs the
# same in tests and in seiton-clock. A closed stretch goes to the writer, one row per day.
#
# States:
#   stands   no project
#   runs     counting
#   asks     the pause limit passed while a video runs: "Still working on ...?"
#   paused   the pause limit passed; the next input resumes (or a click, without auto resume)
#   stopped  stopped by hand; only start() counts again
#
# Where the minutes go (4.6): to the active project, unless a fresh trace says the person writes
# in another one just now (attribute(), told by the Headline from the Claude transcripts). A
# trace switches only the booking, never the active project, and it is no input.
#
# The running stretch lives in a small file on the computer (store), written at most once a
# minute, so a crash loses at most a minute and the project's file only changes when a
# stretch closes. Stretches a project cannot take now (a cloud folder away) are kept there too
# and written later.

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from core import time_log as tl
from core.brand import CONFIG_DIR
from core.perspective_session import is_project

logger = logging.getLogger(__name__)

Writer = Callable[[Path, str, tl.Stretch], Any]
SAVE_EVERY = timedelta(minutes=1)
INPUT_WOBBLE = timedelta(seconds=1)
TRACE_NOTE = "Claude-Spur"  # the note of a row booked by a trace, not by the active project
# The note of a row in the buffer (4.7): the project that was active, offered first when moving.
BUFFER_NOTE = "aktiv: {project}"
Trace = Optional[Tuple[Optional[Path], str]]  # (project, person); project None: one it cannot write


@dataclass(frozen=True)
class ClockSettings:
    pause: timedelta = timedelta(minutes=5)  # the pause limit
    auto_resume: bool = True
    dead_man: bool = True
    answer: timedelta = timedelta(minutes=2)  # how long the question waits for "Yes"
    shortest: timedelta = timedelta(minutes=1)  # a shorter stretch is a glance, not time
    # How long the active project holds after the last sign of work in it (choosing it, a trace
    # in it, 4.7); after that the minutes go to the buffer. None: it holds forever.
    hold: Optional[timedelta] = None
    buffer: Optional[Path] = None  # the buffer project (4.7); None: no buffer
    trace_hold: timedelta = timedelta(minutes=5)  # how long a trace is fresh (4.6; for the light, 4.8)

    @classmethod
    def from_settings(cls, settings) -> "ClockSettings":
        hold = float(settings.get("Time/activeHoldMinutes"))
        return cls(pause=timedelta(minutes=float(settings.get("Time/pauseMinutes"))),
                   auto_resume=bool(settings.get("Time/autoResume")),
                   dead_man=bool(settings.get("Time/deadMan")),
                   hold=timedelta(minutes=hold) if hold > 0 else None)


def rounding_from_settings(settings) -> tl.Rounding:
    return tl.Rounding(step=int(settings.get("Time/roundStep")), mode=settings.get("Time/roundMode"),
                       per=settings.get("Time/roundPer"))


def file_writer(*, language: str) -> Writer:
    """The writer of seiton-clock: the person's file in the project (core/time_log.py). A
    project that is gone (renamed, in the trash) is not made anew as a ghost folder: the stretch
    waits (FileNotFoundError) until someone looks after it."""
    def write(project: Path, person: str, stretch: tl.Stretch) -> None:
        if not is_project(Path(project)):
            raise FileNotFoundError(f"{project}: no project there (renamed or gone?)")
        tl.add(project, person, stretch, language=language)
    return write


def local_now() -> datetime:
    """Now with its zone: differences are real durations, also in the night the clocks change."""
    return datetime.now().astimezone()


def _like(moment: datetime, now: datetime) -> datetime:
    """A moment read from the store, comparable with now (stores of before had no zone)."""
    if moment.tzinfo is None and now.tzinfo is not None:
        return moment.astimezone()
    if moment.tzinfo is not None and now.tzinfo is None:
        return moment.astimezone().replace(tzinfo=None)
    return moment


def default_store() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base) / CONFIG_DIR / "clock.json"


@dataclass
class _Running:
    begin: datetime
    activity: datetime  # the last input (or confirmation) that counts
    kind: str
    project: Optional[Path] = None  # where it is booked: the active project, or a trace's
    person: str = ""
    note: str = ""


@dataclass
class Clock:
    writer: Writer
    store: Optional[Path] = None
    settings: ClockSettings = field(default_factory=ClockSettings)

    def __post_init__(self) -> None:
        self.state = "stands"
        self.project: Optional[Path] = None
        self.person = ""
        self.pending: List[Dict[str, Any]] = []
        self._running: Optional[_Running] = None
        self._asked: Optional[datetime] = None
        self._paused_at: Optional[datetime] = None  # inputs after this resume
        self._saved_activity: Optional[datetime] = None
        self._last_tick: Optional[datetime] = None  # a long gap since: the computer slept
        self._told_later: set = set()  # stretches already reported as waiting
        self._trace: Trace = None  # a fresh trace (4.6), None without
        self._sign: Optional[datetime] = None  # the last sign of work in the active project (4.7)
        self._trace_at: Optional[datetime] = None  # when the trace's prompt was written (4.8)
        self._inhibited = False  # a video holds the session awake (4.8)

    # --- what one does ---------------------------------------------------------------------

    def set_project(self, project: Optional[Path], person: str, now: datetime) -> None:
        """The active project changed (or is gone: None). Switching is an input."""
        if self._running is not None:
            self._close(now)
        self.project = Path(project) if project is not None else None
        self.person = person
        self._sign = now  # choosing a project is a sign of work in it
        if self.state == "stopped":
            pass  # stopped by hand stays stopped, with or without a project
        elif not self._countable():
            self.state = "stands"
        else:
            self._begin(now, "auto")  # without a project too, while a fresh trace counts (rule 2)
        self._save(force=True)

    def attribute(self, trace: Trace, now: datetime, at: Optional[datetime] = None) -> None:
        """A fresh trace (project, person) or none (None): from now on the minutes go there.
        A running stretch closes and goes on in the other project; no input, no state change.
        at: when its prompt was written (the light grows orange with its age, 4.8)."""
        self._trace_at = at if trace is not None else None
        if trace == self._trace:
            return
        if self._in_active(self._trace):
            self._sign = now  # it ends just now: the work in the active project went on until now
        self._trace = (Path(trace[0]) if trace[0] is not None else None, trace[1]) if trace else None
        if self._in_active(self._trace):
            self._sign = now
        if not self._countable():
            # No active project, and the trace went: nothing to count on (rule 2 before rule 3).
            if self._running is not None:
                self._close(now)
            if self.state != "stopped":
                self.state = "stands"
            self._save(force=True)
            return
        if self.state == "stands":
            # A trace without an active project: counting begins at the next input, as after a pause.
            self.state, self._paused_at = "paused", now
            self._save(force=True)
            return
        self._follow(now)

    def _countable(self) -> bool:
        """Whether there is somewhere to count: the active project, or a fresh trace into a
        project it can write (4.6: rule 2 comes before rule 3, also without an active project)."""
        return self.project is not None or (self._trace is not None and self._trace[0] is not None)

    def _in_active(self, trace: Trace) -> bool:
        return trace is not None and self.project is not None and trace[0] == self.project

    def _follow(self, now: datetime) -> None:
        """The running stretch goes on where the minutes go now (a trace, the active project, the
        buffer): it closes and goes on there; no input, no state change. Into the buffer it
        switches when the active project stopped holding, not at the step that sees it."""
        running = self._running
        if running is None or self.state not in ("runs", "asks"):
            return
        project, person, note = self._target(now, running.kind)
        if (project, person, note) == (running.project, running.person, running.note):
            return
        at = now
        if (project is not None and project == self.settings.buffer and self._sign is not None
                and running.project == self.project and running.note == ""):
            # From the active project: it stopped holding at the end of the hold, not now. From
            # a trace the minutes were sure until it went stale just now.
            at = min(now, max(running.begin, self._sign + self.settings.hold))
        asked = self._asked
        self._close(at)
        self._running = _Running(begin=at, activity=running.activity, kind=running.kind,
                                 project=project, person=person, note=note)
        self._asked = asked
        self._save(force=True)

    def start(self, now: datetime) -> None:
        if self.project is None or self.state in ("runs", "asks"):
            return
        self._sign = now
        self._begin(now, "manual")
        self._save(force=True)

    def here(self, now: datetime) -> None:
        """The dead man's key (Caps Lock twice, 2026-12-13): "I work here". A sign of work in the
        active project - the hold begins anew, the minutes come back from the buffer - and a yes
        to the question. It does not start a stopped clock."""
        if self.project is None or self.state == "stopped":
            return
        self._sign = now
        if self.state == "asks":
            self.answer(True, now)
        self._follow(now)
        self._save(force=True)

    def stop(self, now: datetime) -> None:
        if self._running is not None:
            self._close(now)
        if self.project is not None:
            self.state = "stopped"
        self._save(force=True)

    def answer(self, yes: bool, now: datetime) -> None:
        """The answer to "Still working on ...?"."""
        if self.state != "asks" or self._running is None:
            return
        if yes:
            self._running.activity = now
            self._asked = None
            self.state = "runs"
        else:
            self._pause(self._asked or now)
            self._paused_at = now  # the click on "No" is no input that resumes
        self._save(force=True)

    # --- what the system tells -------------------------------------------------------------

    def tick(self, now: datetime, idle: timedelta, inhibited: bool = False) -> None:
        """Every few seconds: the idle time, and whether a video keeps the screensaver away."""
        self._retry()
        state_before = self.state
        last_input = now - idle
        self._inhibited = inhibited
        self.wake(now)
        if self._in_active(self._trace):
            self._sign = now  # a fresh trace in the active project: work goes on there
        self._follow(now)
        if self.state in ("runs", "asks") and self._running is not None:
            running = self._running
            if last_input > running.activity:
                running.activity = last_input
            if self.state == "asks":
                if self._asked is not None and running.activity > self._asked:
                    self.state, self._asked = "runs", None  # an input is a yes
                elif self._asked is not None and now - self._asked > self.settings.answer:
                    self._pause(self._asked)
            elif now - running.activity > self.settings.pause:
                if inhibited and self.settings.dead_man:
                    self.state, self._asked = "asks", now
                else:
                    self._pause(running.activity)
        elif self.state == "paused" and self._countable() and self.settings.auto_resume:
            # Only an input clearly after the pause resumes: the estimate of the last input
            # wobbles by the time it takes to ask the idle time (review 2026-11-18, Z12).
            if self._paused_at is not None and last_input - self._paused_at > INPUT_WOBBLE:
                self._begin(last_input, "auto")
        self._save(force=self.state != state_before)

    def pause_now(self) -> None:
        """The clock ends (logout, shutdown): the running stretch closes at its last activity."""
        if self._running is not None:
            self._pause(self._running.activity)
        self._save(force=True)

    def booked(self) -> Optional[Tuple[Path, datetime]]:
        """Where the running stretch is booked, and since when; None while it stands."""
        running = self._running
        if running is None or running.project is None or self.state not in ("runs", "asks"):
            return None
        return running.project, running.begin

    # --- how sure it is (4.8) ---------------------------------------------------------------------

    def certainty(self, now: datetime) -> str:
        """The traffic light: green all clear, orange getting unsure (a trace or the active project
        past half its hold, a video holding the session awake), red no idea (the buffer, or a
        project it cannot write), grey when it stands."""
        running = self._running
        if running is None or self.state not in ("runs", "asks"):
            return "grey"
        buffer = self.settings.buffer
        if running.project is None or (buffer is not None and running.project == buffer):
            return "red"
        if self.state == "asks" or self._inhibited:
            return "orange"
        if self._trace is not None:
            if self._trace_at is not None and now - self._trace_at > self.settings.trace_hold / 2:
                return "orange"
            return "green"
        if running.kind != "manual" and self.settings.hold is not None and buffer is not None \
                and self._sign is not None and now - self._sign > self.settings.hold / 2:
            return "orange"
        return "green"

    # --- what the top bar shows --------------------------------------------------------------

    def view(self, now: datetime) -> Dict[str, Any]:
        running = now - self._running.begin if self._running is not None else timedelta(0)
        return {"state": self.state, "project": self.project, "running": running}

    # --- after a crash -------------------------------------------------------------------------

    def recover(self, now: datetime) -> None:
        """Read the store of a clock that did not close: its stretch ends at its last activity."""
        data = self._load()
        if not data:
            return
        self.pending = list(data.get("pending", []))
        project = data.get("project")
        self.project = Path(project) if project else None
        self.person = data.get("person", "")
        state = data.get("state", "stands")
        running = data.get("running")
        if running:
            booked = running.get("project", project)  # stores of before: the active project
            self._running = _Running(begin=_like(datetime.fromisoformat(running["begin"]), now),
                                     activity=_like(datetime.fromisoformat(running["activity"]), now),
                                     kind=running["kind"], project=Path(booked) if booked else None,
                                     person=running.get("person", self.person),
                                     note=running.get("note", ""))
            self._pause(self._running.activity)
        elif state == "stopped" and self.project is not None:
            self.state = "stopped"
        elif self.project is not None:
            self.state = "paused"
            self._paused_at = now
        self._retry()
        self._save(force=True)

    # --- inside --------------------------------------------------------------------------------

    def wake(self, now: datetime) -> None:
        """Called first on each step (tick does it too). Did the process stand still (suspend,
        lid closed) since the last one, the idle time does not count the sleep, and waking is a
        fresh input: the stretch ends where it was left."""
        slept = self._last_tick is not None and now - self._last_tick > self.settings.pause
        self._last_tick = now
        if slept and self.state in ("runs", "asks") and self._running is not None:
            asked = self._asked if self.state == "asks" else None
            self._pause(asked or self._running.activity)

    def _target(self, now: datetime, kind: str) -> Tuple[Optional[Path], str, str]:
        """Where a minute goes (4.6, 4.7): a fresh trace; the active project while it holds, or
        always when counted by hand; else the buffer."""
        if self._trace is not None:
            return self._trace[0], self._trace[1], TRACE_NOTE
        if kind != "manual" and self._unsure(now):
            return self.settings.buffer, self.person, BUFFER_NOTE.format(project=self.project.name)
        return self.project, self.person, ""

    def _unsure(self, now: datetime) -> bool:
        """The active project stopped holding: no sign of work in it for longer than the hold."""
        hold, buffer = self.settings.hold, self.settings.buffer
        return (hold is not None and buffer is not None and self.project is not None
                and self.project != buffer and self._sign is not None and now - self._sign > hold)

    def _begin(self, now: datetime, kind: str) -> None:
        project, person, note = self._target(now, kind)
        self._running = _Running(begin=now, activity=now, kind=kind, project=project, person=person, note=note)
        self._asked = None
        self.state = "runs"

    def _pause(self, end: datetime) -> None:
        self._close(end)
        self.state = "paused"
        self._paused_at = end

    def _close(self, end: datetime) -> None:
        running, self._running, self._asked = self._running, None, None
        if running is None or running.project is None:
            return  # no project, or one the clock cannot write
        duration = end - running.begin
        if duration < self.settings.shortest:
            return
        for stretch in tl.split_days(running.begin, duration, kind=running.kind, note=running.note):
            self.pending.append(_to_json(running.project, running.person, stretch))
        self._retry()

    def _retry(self) -> None:
        left = []
        for item in self.pending:
            try:
                project, person, stretch = _from_json(item)
                self.writer(project, person, stretch)
            except OSError as error:
                key = json.dumps(item, sort_keys=True)
                if key not in self._told_later:  # told once, not every 15 seconds
                    self._told_later.add(key)
                    logger.info("clock.write later project=%s error=%s", item.get("project"), error)
                left.append(item)
            except (ValueError, KeyError, TypeError) as error:
                # never writable (outside the projects, a broken entry): waiting would not help
                logger.warning("clock.write dropped project=%s error=%s", item.get("project"), error)
        self._told_later &= {json.dumps(item, sort_keys=True) for item in left}
        if len(left) != len(self.pending):
            self.pending = left
            self._save(force=True)

    def _save(self, force: bool = False) -> None:
        if self.store is None:
            return
        activity = self._running.activity if self._running is not None else None
        if not force:
            if activity is None:
                return
            if self._saved_activity is not None and activity - self._saved_activity < SAVE_EVERY:
                return
        data = {"state": self.state, "project": str(self.project) if self.project else None,
                "person": self.person, "pending": self.pending,
                "running": None if self._running is None else {
                    "begin": self._running.begin.isoformat(),
                    "activity": self._running.activity.isoformat(), "kind": self._running.kind,
                    "project": str(self._running.project) if self._running.project else None,
                    "person": self._running.person, "note": self._running.note}}
        self.store.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.store.with_name(f".{self.store.name}.writing")
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temporary, self.store)
        self._saved_activity = activity

    def _load(self) -> Optional[Dict[str, Any]]:
        if self.store is None:
            return None
        try:
            return json.loads(self.store.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None


def _to_json(project: Path, person: str, stretch: tl.Stretch) -> Dict[str, Any]:
    return {"project": str(project), "person": person, "day": stretch.day.isoformat(),
            "start": stretch.start.isoformat() if stretch.start else None,
            "seconds": stretch.duration.total_seconds(), "kind": stretch.kind, "note": stretch.note}


def _from_json(item: Dict[str, Any]):
    stretch = tl.Stretch(day=date.fromisoformat(item["day"]),
                         start=time.fromisoformat(item["start"]) if item.get("start") else None,
                         duration=timedelta(seconds=item["seconds"]), kind=item["kind"],
                         note=item.get("note", ""))
    return Path(item["project"]), item["person"], stretch
