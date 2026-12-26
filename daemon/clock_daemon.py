# clock_daemon.py - seiton-clock: the clock of the time tracking, running
#
# See "Designdocument Time.md", sections 4 and 7. Every 15 seconds it reads the active project
# (written by the top bar), asks the idle time and whether a video runs, and tells the clock
# (core/clock.py). Started by cli/seiton_clock.py, normally in its sandbox: then it writes the
# time files through the drive of its role (--drive), and sees nothing else of the projects.

from __future__ import annotations

import argparse
import logging
import signal
import sys
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import clock_widget as cw  # noqa: E402
from core.clock import Clock, ClockSettings, default_store, file_writer, local_now  # noqa: E402
from core.clock_sources import (KDE_LOCK_AFTER, HeadlineIdle, HeadlineTrace, IdleTime, Inhibited,  # noqa: E402
                                active_file, idle_file, read_active, trace_file)

logger = logging.getLogger(__name__)
TICK = 15.0  # seconds
LISTEN = 1.0  # how often it looks for the Headline's commands


class Widget:
    """The clock as the Headline's widget (core/clock_widget.py): where its view goes, its ledger."""

    def __init__(self, folder: Path, ledger: "cw.Ledger", language: str = "de",
                 spent=None, shows: str = "total") -> None:
        self.folder = Path(folder)
        self.ledger = ledger
        self.language = language
        self.spent = spent  # the time in a project from its time file (cw.spent_from)
        self.shows = shows  # beside the projects worked on last: total, week, today


class ClockService:
    """One step of the running clock: the active project, then the idle time; as a widget its
    view after each step, and the Headline's commands in between."""

    def __init__(self, clock: Clock, *, active: Path, idle: Callable[[], Optional[timedelta]],
                 inhibited: Callable[[], bool], now: Callable[[], datetime] = local_now,
                 widget: Optional[Widget] = None, projects_root: Optional[Path] = None,
                 trace: Callable[[], Optional[Tuple[Path, str]]] = lambda: None) -> None:
        self.clock = clock
        self.active = active
        self.idle = idle
        self.inhibited = inhibited
        self.now = now
        self.widget = widget
        self.projects_root = Path(projects_root) if projects_root is not None else None
        self.trace = trace  # where the person wrote just now (4.6), None without a fresh trace
        self._traced: Optional[Path] = None
        self._seen = (None, "")
        self._outside_said: set = set()
        self._idle_unknown_said = False

    def show(self) -> None:
        if self.widget is not None:
            cw.write_view(self.widget.folder, cw.render(self.clock, self.widget.ledger, self.now(),
                                                        language=self.widget.language,
                                                        spent=self.widget.spent, shows=self.widget.shows))

    def listen(self) -> bool:
        """The Headline's commands (start, stop, yes, no); True when there were any."""
        if self.widget is None:
            return False
        commands = cw.take_commands(self.widget.folder)
        for command in commands:
            cw.obey(self.clock, command, self.now())
        if commands:
            self.show()
        return bool(commands)

    def _inside(self, project: Optional[Path]) -> Optional[Path]:
        """The active project, if the clock can write it: below its projects root. One in another
        root (A11) counts as no project - better not counting than counting time it must drop."""
        if project is None or self.projects_root is None:
            return project
        if self.projects_root in Path(project).parents:
            return project
        if project not in self._outside_said:
            self._outside_said.add(project)
            logger.warning("clock.outside project=%s root=%s: not counted", project, self.projects_root)
        return None

    def _attribute(self, now: datetime) -> None:
        """A fresh trace books the minutes to its project; one the clock cannot write (outside
        its root) is not counted - adding the past fills it in later."""
        trace = self.trace()
        if trace is not None and self._inside(trace[0]) is None:
            trace = (None, "")
        stamp = getattr(self.trace, "at", None) if trace is not None else None
        at = datetime.fromtimestamp(stamp, tz=now.tzinfo) if isinstance(stamp, (int, float)) else None
        self.clock.attribute(trace, now, at=at)
        project = trace[0] if trace is not None else None
        if project is not None and project != self._traced and self.widget is not None:
            self.widget.ledger.seen(project, now, trace[1])
        self._traced = project

    def step(self) -> None:
        now = self.now()
        self.clock.wake(now)  # first: a switch right after waking must not count the sleep
        project, person = read_active(self.active)
        project = self._inside(project)
        if (project, person) != self._seen:
            self._seen = (project, person)
            self.clock.set_project(project, person, now)
            if project is not None and self.widget is not None:
                self.widget.ledger.seen(project, now, person)
        self._attribute(now)
        idle = self.idle()
        if idle is None:
            # No source answers: the clock cannot see a pause, only a switch of project.
            if not self._idle_unknown_said:
                logger.warning("clock.idle unknown: pauses are not seen")
                self._idle_unknown_said = True
            idle = timedelta(0)
        self.clock.tick(now, idle, inhibited=self.inhibited() if self.clock.state in ("runs", "asks") else False)
        self.show()


def drive_writers(drive: Path, projects_root: Path, *, language: str):
    """Writer and reader of the time files through the role's drive. Written without a helper
    file: the drive lets the person write their own file ({Self}.md), nothing beside it."""
    from core.role_drive import drive_path, drive_writer
    writer = drive_writer(drive, projects_root, language=language, add=_add_where_the_project_is)
    spent = cw.spent_from(lambda project, person: drive_path(drive, projects_root, project, person))
    return writer, spent


def _add_where_the_project_is(path: Path, person: str, stretch, *, language: str):
    """Into the project's time file on the drive - only when the drive shows the project. A
    project that is gone (moved, renamed) is not shown: the drive would fall back to the project
    above it, and the row would land there in a folder of its own (2026-12-26). It waits instead
    (FileNotFoundError: the clock keeps it pending), as file_writer does outside the sandbox."""
    if not path.parent.is_dir():
        raise FileNotFoundError(f"{path.parent}: no project there on the drive (moved or gone?)")
    return cw.tl.add_to_file(path, person, stretch, language=language, atomic=False)


def idle_time(lock_after_minutes: float, told: Path) -> IdleTime:
    """The idle time from the session's sources; under Wayland the Headline tells it in the
    file told; KDE under Wayland itself only tells the screen lock, which comes
    lock_after_minutes after the last input (the launcher reads it from KDE)."""
    return IdleTime(lock_after=timedelta(minutes=lock_after_minutes), headline=HeadlineIdle(told))


def clock_settings(args: argparse.Namespace) -> ClockSettings:
    hold = args.hold if args.hold is not None else 0.0
    return ClockSettings(pause=timedelta(minutes=args.pause), auto_resume=not args.no_resume,
                         dead_man=not args.no_dead_man,
                         hold=timedelta(minutes=hold) if hold > 0 and args.buffer is not None else None,
                         buffer=args.buffer)


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="The clock of the time tracking.")
    parser.add_argument("--drive", type=Path, help="the role's /0_Admin/Zeitaufwand (in the sandbox)")
    parser.add_argument("--projects-root", type=Path, help="the projects root the drive shows")
    parser.add_argument("--store", type=Path, default=None)
    parser.add_argument("--active", type=Path, default=None)
    parser.add_argument("--widget", type=Path, default=None, help="the folder of its widget in the Headline")
    parser.add_argument("--recent", default="total", choices=list(cw.SHOWS),
                        help="the time beside the projects worked on last")
    parser.add_argument("--language", default="de", choices=["de", "en"])
    parser.add_argument("--pause", type=float, default=5.0, help="the pause limit in minutes")
    parser.add_argument("--no-resume", action="store_true")
    parser.add_argument("--no-dead-man", action="store_true")
    parser.add_argument("--idle-file", type=Path, default=None,
                        help="where the Headline tells since when no input came (Wayland)")
    parser.add_argument("--trace-file", type=Path, default=None,
                        help="where the Headline tells in which project the person wrote last")
    parser.add_argument("--lock-after", type=float, default=KDE_LOCK_AFTER.total_seconds() / 60,
                        help="KDE: minutes from the last input to the screen lock (0: locked by hand)")
    parser.add_argument("--buffer", type=Path, default=None,
                        help="the buffer project (4.7): where the minutes go when the active project stops holding")
    parser.add_argument("--hold", type=float, default=None,
                        help="minutes the active project holds after the last sign of work in it (0: forever)")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = make_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")

    if args.drive is not None:
        if args.projects_root is None:
            parser.error("--drive needs --projects-root")
        writer, spent = drive_writers(args.drive, args.projects_root, language=args.language)
    else:
        writer = file_writer(language=args.language)
        spent = cw.spent_from(cw.tl.time_file)
    settings = clock_settings(args)
    store = args.store or default_store()
    ledger = cw.Ledger(store.with_name("ledger.json"))
    clock = Clock(writer=cw.counting(writer, ledger), store=store, settings=settings)
    clock.recover(local_now())
    widget = Widget(folder=args.widget or cw.folder(), ledger=ledger, language=args.language,
                    spent=spent, shows=args.recent)
    service = ClockService(clock, active=args.active or active_file(), idle=idle_time(args.lock_after, args.idle_file or idle_file()),
                           inhibited=Inhibited(),
                           widget=widget, projects_root=args.projects_root,
                           trace=HeadlineTrace(args.trace_file or trace_file()))

    ending = threading.Event()
    for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(signum, lambda *_: ending.set())
    logger.info("clock.start store=%s active=%s drive=%s", clock.store, service.active, args.drive)
    beats = int(TICK / LISTEN)
    beat = 0
    while not ending.is_set():
        try:
            if beat == 0:
                service.step()
            else:
                service.listen()
        except Exception:  # one bad step must not end the clock
            logger.exception("clock.step failed")
        beat = (beat + 1) % beats
        ending.wait(LISTEN)
    clock.pause_now()
    logger.info("clock.end")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
