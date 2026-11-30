"""The Headline tells the clock the idle time under Wayland (apps/Headline/idle_report.py,
"Designdocument Time.md" 4.2): the compositor's notice "idled" after a minute without input
becomes "no input since a minute ago", "resumed" becomes "input now"; it writes anew every
minute, so a Headline that is gone is no longer believed, and takes the file away at its end.
A fake notifier on a pipe stands in for Wayland."""

import os
from datetime import timedelta

import pytest
from PySide6.QtCore import QCoreApplication

from apps.Headline import idle_report as ir
from core import clock_sources as cs


class FakeNotifier:
    """Like core.wayland_idle.IdleNotifier: a readable fd, dispatch() calls the callbacks."""

    def __init__(self, seconds, on_idle, on_resume):
        self.seconds, self.on_idle, self.on_resume = seconds, on_idle, on_resume
        self.read_end, self.write_end = os.pipe()
        self.queued = []
        self.closed = False

    def fileno(self):
        return self.read_end

    def tell(self, what):
        self.queued.append(what)
        os.write(self.write_end, b"x")

    def dispatch(self):
        os.read(self.read_end, 1)
        for what in self.queued:
            (self.on_idle if what == "idled" else self.on_resume)()
        self.queued.clear()
        return True

    def close(self):
        self.closed = True
        os.close(self.read_end), os.close(self.write_end)


@pytest.fixture
def started(tmp_path):
    made = {}

    def connect(seconds, on_idle, on_resume):
        made["notifier"] = FakeNotifier(seconds, on_idle, on_resume)
        return made["notifier"]

    clock = {"now": 1000.0}
    place = tmp_path / "run" / "idle.json"
    report = ir.IdleReport.start(place, connect=connect, now=lambda: clock["now"])
    yield report, made.get("notifier"), place, clock
    if report is not None:
        report.stop()


def _settle():
    for _ in range(5):
        QCoreApplication.processEvents()


def test_at_its_start_there_is_input(started):
    report, notifier, place, clock = started
    assert notifier.seconds == ir.IDLE_AFTER == 60
    assert cs.HeadlineIdle(place, now=lambda: clock["now"]).idle(None) == timedelta(0)


def test_idled_means_no_input_since_a_minute_ago(started):
    report, notifier, place, clock = started
    clock["now"] = 1100.0
    notifier.tell("idled")
    _settle()
    assert cs.HeadlineIdle(place, now=lambda: 1200.0).idle(None) == timedelta(seconds=200 - 40)


def test_resumed_means_input_now(started):
    report, notifier, place, clock = started
    notifier.tell("idled")
    _settle()
    notifier.tell("resumed")
    _settle()
    assert cs.HeadlineIdle(place, now=lambda: clock["now"]).idle(None) == timedelta(0)


def test_it_writes_anew_while_it_runs(started):
    report, notifier, place, clock = started
    notifier.tell("idled")
    _settle()
    clock["now"] = 1000.0 + 600
    report.beat()
    told = cs.HeadlineIdle(place, now=lambda: clock["now"]).idle(None)
    assert told == timedelta(seconds=600 + ir.IDLE_AFTER)  # still idle, and believed


def test_at_its_end_it_takes_the_file_away(started):
    report, notifier, place, clock = started
    report.stop()
    assert not place.exists() and notifier.closed


def test_without_wayland_it_tells_nothing(tmp_path):
    place = tmp_path / "idle.json"
    assert ir.IdleReport.start(place, connect=lambda *a, **k: None) is None
    assert not place.exists()
