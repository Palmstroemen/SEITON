"""The clock of the time tracking (core/clock.py, "Designdocument Time.md", section 4): it counts
while one works in the active project, stops after the pause limit without input (the idle
minutes do not count), asks when only a video runs (the dead man's button), can be stopped and
started by hand, and survives a crash. No Qt, no system: the time, the idle time and the
writer are handed in."""

import json
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest

from core import clock as ck
from core import time_log as tl

T0 = datetime(2026, 11, 16, 9, 0)
KITCHEN = Path("/p/Küche")
HUBER = Path("/p/Huber")


def at(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def idle(minutes: float) -> timedelta:
    return timedelta(minutes=minutes)


class Writer:
    def __init__(self):
        self.written = []
        self.failing = False

    def __call__(self, project, person, stretch):
        if self.failing:
            raise OSError("cloud folder not there")
        self.written.append((project, person, stretch))

    def stretches(self):
        return [(p, s.start, s.duration, s.kind) for p, _person, s in self.written]


@pytest.fixture
def writer():
    return Writer()


@pytest.fixture
def clock(writer, tmp_path):
    return ck.Clock(writer=writer, store=tmp_path / "clock.json")


def minutes(m):
    return timedelta(minutes=m)


# --- counting --------------------------------------------------------------------------------

def test_without_a_project_the_clock_stands(clock, writer):
    clock.tick(at(1), idle(0))
    assert clock.state == "stands" and writer.written == []


def test_it_counts_in_the_active_project_until_one_switches(clock, writer):
    clock.set_project(KITCHEN, "Oliver", at(0))
    for m in range(1, 30):
        clock.tick(at(m), idle(0.2))
    clock.set_project(HUBER, "Oliver", at(30))
    assert writer.stretches() == [(KITCHEN, time(9, 0), minutes(30), "auto")]
    assert writer.written[0][1] == "Oliver"
    assert clock.state == "runs" and clock.project == HUBER


def test_after_the_pause_limit_it_stops_at_the_last_input(clock, writer):
    clock.set_project(KITCHEN, "Oliver", at(0))
    clock.tick(at(10), idle(0))
    clock.tick(at(16), idle(6))  # last input at 9:10, the limit is 5 minutes
    assert writer.stretches() == [(KITCHEN, time(9, 0), minutes(10), "auto")]
    assert clock.state == "paused"


def test_the_next_input_resumes_in_the_same_project(clock, writer):
    clock.set_project(KITCHEN, "Oliver", at(0))
    clock.tick(at(10), idle(0))
    clock.tick(at(16), idle(6))
    clock.tick(at(60), idle(50))  # lunch
    clock.tick(at(75), idle(0.5))  # back at 10:14:30
    assert clock.state == "runs"
    clock.set_project(None, "Oliver", at(80))
    assert writer.stretches()[-1] == (KITCHEN, time(10, 14, 30), timedelta(minutes=5, seconds=30), "auto")


def test_without_automatic_resume_it_waits_for_a_click(writer, tmp_path):
    clock = ck.Clock(writer=writer, store=tmp_path / "c.json", settings=ck.ClockSettings(auto_resume=False))
    clock.set_project(KITCHEN, "Oliver", at(0))
    clock.tick(at(16), idle(16))
    clock.tick(at(30), idle(0))
    assert clock.state == "paused"
    clock.start(at(31))
    clock.stop(at(41))
    assert writer.stretches()[-1] == (KITCHEN, time(9, 31), minutes(10), "manual")


def test_the_pause_limit_is_a_setting(writer, tmp_path):
    clock = ck.Clock(writer=writer, store=tmp_path / "c.json", settings=ck.ClockSettings(pause=minutes(10)))
    clock.set_project(KITCHEN, "Oliver", at(0))
    clock.tick(at(8), idle(8))
    assert clock.state == "runs"


def test_a_stretch_does_not_run_over_midnight(clock, writer):
    late = datetime(2026, 11, 16, 23, 30)
    clock.set_project(KITCHEN, "Oliver", late)
    clock.tick(late + minutes(45), idle(0))
    clock.set_project(None, "Oliver", late + minutes(60))
    assert [(s.day, s.start, s.duration) for _p, _o, s in writer.written] == [
        (date(2026, 11, 16), time(23, 30), minutes(30)), (date(2026, 11, 17), time(0, 0), minutes(30))]


def test_a_glance_into_a_project_is_not_time(clock, writer):
    clock.set_project(KITCHEN, "Oliver", at(0))
    clock.set_project(HUBER, "Oliver", at(0.5))  # passing through
    clock.set_project(None, "Oliver", at(20))
    assert [p for p, *_ in writer.stretches()] == [HUBER]


# --- video and the dead man's button ---------------------------------------------------------

def test_with_a_video_it_asks_instead_of_stopping(clock, writer):
    clock.set_project(KITCHEN, "Oliver", at(0))
    clock.tick(at(6), idle(6), inhibited=True)
    assert clock.state == "asks" and writer.written == []


def test_yes_keeps_counting_and_it_asks_again_after_the_next_limit(clock, writer):
    clock.set_project(KITCHEN, "Oliver", at(0))
    clock.tick(at(6), idle(6), inhibited=True)
    clock.answer(True, at(6.5))
    clock.tick(at(10), idle(10), inhibited=True)
    assert clock.state == "runs"
    clock.tick(at(12), idle(12), inhibited=True)
    assert clock.state == "asks"


def test_no_ends_the_stretch_when_it_asked(clock, writer):
    clock.set_project(KITCHEN, "Oliver", at(0))
    clock.tick(at(6), idle(6), inhibited=True)
    clock.answer(False, at(7))
    assert writer.stretches() == [(KITCHEN, time(9, 0), minutes(6), "auto")]
    assert clock.state == "paused"


def test_no_answer_within_two_minutes_is_a_no(clock, writer):
    clock.set_project(KITCHEN, "Oliver", at(0))
    clock.tick(at(6), idle(6), inhibited=True)
    clock.tick(at(7), idle(7), inhibited=True)
    assert clock.state == "asks"
    clock.tick(at(8.5), idle(8.5), inhibited=True)
    assert writer.stretches() == [(KITCHEN, time(9, 0), minutes(6), "auto")]


def test_an_input_while_it_asks_is_a_yes(clock, writer):
    clock.set_project(KITCHEN, "Oliver", at(0))
    clock.tick(at(6), idle(6), inhibited=True)
    clock.tick(at(7), idle(0.1), inhibited=True)
    assert clock.state == "runs" and writer.written == []


def test_without_the_dead_mans_button_a_video_does_not_count(writer, tmp_path):
    clock = ck.Clock(writer=writer, store=tmp_path / "c.json", settings=ck.ClockSettings(dead_man=False))
    clock.set_project(KITCHEN, "Oliver", at(0))
    clock.tick(at(3), idle(0))
    clock.tick(at(9), idle(6), inhibited=True)
    assert clock.state == "paused" and writer.stretches() == [(KITCHEN, time(9, 0), minutes(3), "auto")]


# --- by hand -----------------------------------------------------------------------------------

def test_stopped_by_hand_it_stays_stopped_even_with_input(clock, writer):
    clock.set_project(KITCHEN, "Oliver", at(0))
    clock.stop(at(20))
    clock.tick(at(25), idle(0))
    clock.set_project(HUBER, "Oliver", at(26))
    assert clock.state == "stopped" and clock.project == HUBER
    assert writer.stretches() == [(KITCHEN, time(9, 0), minutes(20), "auto")]


def test_started_by_hand_it_counts_as_manual_and_the_pause_limit_still_applies(clock, writer):
    clock.set_project(KITCHEN, "Oliver", at(0))
    clock.stop(at(20))
    clock.start(at(30))
    clock.tick(at(40), idle(0))
    clock.tick(at(46), idle(6))
    assert writer.stretches()[-1] == (KITCHEN, time(9, 30), minutes(10), "manual")


def test_start_without_a_project_does_nothing(clock, writer):
    clock.start(at(0))
    assert clock.state == "stands"


# --- what the top bar shows --------------------------------------------------------------------

def test_the_view_for_the_button(clock):
    assert clock.view(at(0)) == {"state": "stands", "project": None, "running": timedelta(0)}
    clock.set_project(KITCHEN, "Oliver", at(0))
    clock.tick(at(30), idle(0))
    view = clock.view(at(30))
    assert view["state"] == "runs" and view["project"] == KITCHEN and view["running"] == minutes(30)


# --- a crash, a cloud folder away ----------------------------------------------------------------

def test_after_a_crash_the_stretch_is_closed_at_its_last_activity(writer, tmp_path):
    store = tmp_path / "clock.json"
    first = ck.Clock(writer=writer, store=store)
    first.set_project(KITCHEN, "Oliver", at(0))
    for m in range(1, 41):
        first.tick(at(m), idle(0))
    # the computer goes off; hours later
    second = ck.Clock(writer=writer, store=store)
    second.recover(at(300))
    assert writer.stretches() == [(KITCHEN, time(9, 0), minutes(40), "auto")]
    assert second.state == "paused" and second.project == KITCHEN


def test_the_store_is_not_written_more_than_each_minute(writer, tmp_path):
    store = tmp_path / "clock.json"
    clock = ck.Clock(writer=writer, store=store)
    clock.set_project(KITCHEN, "Oliver", at(0))
    written = store.stat().st_mtime_ns
    saved = json.loads(store.read_text())
    clock.tick(at(0.25), idle(0))
    assert json.loads(store.read_text()) == saved
    clock.tick(at(1.25), idle(0))
    assert json.loads(store.read_text()) != saved


def test_a_stretch_the_project_cannot_take_now_is_kept_and_written_later(writer, clock):
    clock.set_project(KITCHEN, "Oliver", at(0))
    writer.failing = True
    clock.set_project(HUBER, "Oliver", at(10))
    assert writer.written == [] and len(clock.pending) == 1
    writer.failing = False
    clock.tick(at(11), idle(0))
    assert writer.stretches() == [(KITCHEN, time(9, 0), minutes(10), "auto")] and clock.pending == []


def test_pending_stretches_survive_a_crash(writer, tmp_path):
    store = tmp_path / "clock.json"
    first = ck.Clock(writer=writer, store=store)
    first.set_project(KITCHEN, "Oliver", at(0))
    writer.failing = True
    first.set_project(None, "Oliver", at(10))
    writer.failing = False
    second = ck.Clock(writer=writer, store=store)
    second.recover(at(60))
    assert writer.stretches() == [(KITCHEN, time(9, 0), minutes(10), "auto")]


# --- settings ----------------------------------------------------------------------------------

def test_the_settings_come_from_setup(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    from core.settings import Settings
    settings = Settings()
    assert ck.ClockSettings.from_settings(settings) == ck.ClockSettings(hold=minutes(15))  # 4.7
    settings.set("Time/pauseMinutes", 10)
    settings.set("Time/deadMan", False)
    settings.set("Time/roundStep", "15")
    assert ck.ClockSettings.from_settings(settings).pause == minutes(10)
    assert ck.ClockSettings.from_settings(settings).dead_man is False
    assert ck.rounding_from_settings(settings) == tl.Rounding(step=15)
    settings.set("Time/activeHoldMinutes", 0)
    assert ck.ClockSettings.from_settings(settings).hold is None  # 0: it holds forever


def test_the_writer_writes_the_persons_file(tmp_path):
    (tmp_path / ".seiton").mkdir()
    (tmp_path / ".seiton" / "Project.md").write_text("# Project\n", encoding="utf-8")
    write = ck.file_writer(language="de")
    stretch = tl.Stretch(day=date(2026, 11, 16), start=time(9, 0), duration=minutes(30), kind="auto")
    write(tmp_path, "Oliver", stretch)
    assert tl.read(tl.time_file(tmp_path, "Oliver")).stretches == [stretch]


def test_a_stretch_no_project_can_ever_take_is_dropped(clock):
    def refuse(project, person, stretch):
        raise ValueError("outside the projects")
    clock.writer = refuse
    clock.set_project(KITCHEN, "Oliver", at(0))
    clock.set_project(None, "Oliver", at(10))
    assert clock.pending == []


def test_when_the_clock_ends_the_stretch_closes_at_the_last_activity(clock, writer):
    clock.set_project(KITCHEN, "Oliver", at(0))
    clock.tick(at(20), idle(2))
    clock.pause_now()
    assert writer.stretches() == [(KITCHEN, time(9, 0), minutes(18), "auto")]
    assert clock.state == "paused"


# --- found in the review of 2026-11-18 ------------------------------------------------------

def test_a_sleep_between_two_ticks_is_not_time(clock, writer):
    # Z1: the lid closed at 9:10, opened the next morning; the idle time knows nothing of the
    # night and the unlocking is a fresh input.
    clock.set_project(KITCHEN, "Oliver", at(0))
    clock.tick(at(10), idle(0))
    morning = at(10 + 14 * 60)
    clock.tick(morning, timedelta(seconds=3))
    assert writer.stretches() == [(KITCHEN, time(9, 0), minutes(10), "auto")]
    assert clock.state == "runs"  # resumed at the input after waking
    clock.set_project(None, "Oliver", morning + minutes(30))
    assert writer.stretches()[-1][1:] == ((morning - timedelta(seconds=3)).time(),
                                          minutes(30) + timedelta(seconds=3), "auto")


def test_a_sleep_while_it_asks_closes_at_the_question(clock, writer):
    clock.set_project(KITCHEN, "Oliver", at(0))
    clock.tick(at(6), idle(6), inhibited=True)
    assert clock.state == "asks"
    clock.tick(at(6 + 8 * 60), timedelta(seconds=2), inhibited=False)
    assert writer.stretches()[0] == (KITCHEN, time(9, 0), minutes(6), "auto")


def test_no_is_not_an_input_that_resumes(clock, writer):
    # Z3: the click on "No" came after the question; only an input after the answer resumes.
    clock.set_project(KITCHEN, "Oliver", at(0))
    clock.tick(at(6), idle(6), inhibited=True)
    clock.answer(False, at(7))
    clock.tick(at(7.25), idle(0.25), inhibited=True)  # the video runs on, no input since "No"
    assert clock.state == "paused"
    clock.tick(at(9), idle(0.1))
    assert clock.state == "runs"


def _project(folder: Path) -> Path:
    (folder / ".seiton").mkdir(parents=True)
    (folder / ".seiton" / "Project.md").write_text("# Project\n", encoding="utf-8")
    return folder


def test_the_writer_makes_no_ghost_of_a_project_that_is_gone(tmp_path):
    # X1: renamed or in the trash - the old place must not come back as a folder.
    write = ck.file_writer(language="de")
    stretch = tl.Stretch(day=date(2026, 11, 16), start=time(9, 0), duration=minutes(30), kind="auto")
    with pytest.raises(FileNotFoundError):
        write(tmp_path / "Proj", "Oliver", stretch)
    assert not (tmp_path / "Proj").exists()


def test_after_a_rename_the_stretch_waits_and_is_told_once(tmp_path, caplog):
    proj = _project(tmp_path / "Proj")
    clock = ck.Clock(writer=ck.file_writer(language="de"), store=tmp_path / "c.json")
    clock.set_project(proj, "Oliver", at(0))
    proj.rename(tmp_path / "Proj2")
    with caplog.at_level("INFO", logger="core.clock"):
        clock.set_project(tmp_path / "Proj2", "Oliver", at(20))
        for m in range(21, 25):
            clock.tick(at(m), idle(0))
    assert not (tmp_path / "Proj").exists()
    assert len(clock.pending) == 1
    assert sum("clock.write later" in r.getMessage() for r in caplog.records) == 1


def test_without_its_helper_file_the_writer_needs_only_the_file(tmp_path):
    # Z6: through the drive only {Self}.md may be written, not a helper file beside it.
    folder = tmp_path / "Zeitaufwand"
    folder.mkdir()
    path = folder / "Oliver.md"
    stretch = tl.Stretch(day=date(2026, 11, 16), start=time(9, 0), duration=minutes(30), kind="auto")
    later = tl.Stretch(day=date(2026, 11, 16), start=time(14, 0), duration=minutes(30), kind="auto")
    tl.add_to_file(path, "Oliver", stretch, language="de")
    folder.chmod(0o555)  # the file may be written, nothing new beside it
    try:
        with pytest.raises(PermissionError):
            tl.add_to_file(path, "Oliver", later, language="de")
        tl.add_to_file(path, "Oliver", later, language="de", atomic=False)
    finally:
        folder.chmod(0o755)
    assert tl.read(path).stretches == [stretch, later]
    assert sorted(p.name for p in folder.iterdir()) == ["Oliver.md"]


@pytest.fixture
def vienna(monkeypatch):
    import time as systime
    monkeypatch.setenv("TZ", "Europe/Vienna")
    systime.tzset()
    yield
    monkeypatch.undo()
    systime.tzset()


def test_the_night_of_the_clock_change_counts_real_hours(vienna):
    # Z9: 24 to 25 October 2026 has 25 hours; a stretch over it is split at the real midnights.
    begin = datetime(2026, 10, 24, 23, 0).astimezone()
    parts = tl.split_days(begin, timedelta(hours=27), kind="auto")
    assert [(p.day, p.start, p.duration) for p in parts] == [
        (date(2026, 10, 24), time(23, 0), timedelta(hours=1)),
        (date(2026, 10, 25), time(0, 0), timedelta(hours=25)),
        (date(2026, 10, 26), time(0, 0), timedelta(hours=1))]


def test_an_hour_in_the_spring_night_is_an_hour(vienna, writer, tmp_path):
    clock = ck.Clock(writer=writer, store=tmp_path / "c.json")
    begin = datetime(2026, 3, 29, 1, 30).astimezone()
    clock.set_project(KITCHEN, "Oliver", begin)
    for k in range(1, 240):
        clock.tick(begin + timedelta(seconds=15 * k), timedelta(seconds=2))
    clock.set_project(None, "Oliver", begin + timedelta(hours=1))
    assert [s.duration for _p, _o, s in writer.written] == [timedelta(hours=1)]


def test_a_store_written_without_a_zone_is_read_with_one(vienna, writer, tmp_path):
    store = tmp_path / "c.json"
    store.write_text(json.dumps({"state": "runs", "project": str(KITCHEN), "person": "Oliver", "pending": [],
                                 "running": {"begin": "2026-11-16T09:00:00", "activity": "2026-11-16T09:20:00",
                                             "kind": "auto"}}), encoding="utf-8")
    clock = ck.Clock(writer=writer, store=store)
    clock.recover(datetime(2026, 11, 16, 10, 0).astimezone())
    clock.tick(datetime(2026, 11, 16, 10, 1).astimezone(), timedelta(seconds=1))
    assert writer.stretches() == [(KITCHEN, time(9, 0), minutes(20), "auto")]


def test_a_wobbling_idle_time_does_not_wake_the_paused_clock(clock, writer):
    # Z12 (review 2026-11-18): now is taken before the idle time is asked; the estimate of the
    # last input wobbles by that delay, and a later, smaller delay looked like a new input.
    clock.set_project(KITCHEN, "Oliver", at(0))
    clock.tick(at(10), idle(0))
    clock.tick(at(16), idle(6))  # paused at 9:10
    assert clock.state == "paused"
    clock.tick(at(16.25), idle(6.25) - timedelta(milliseconds=400))  # 9:10:00.4 - no input
    assert clock.state == "paused"
    clock.tick(at(17), idle(0.1))  # a real input
    assert clock.state == "runs"


# --- traces of work (4.6): the minutes go where the person writes ------------------------------

CLAUDE = Path("/p/Claude-Projekt")


def test_a_fresh_trace_books_to_its_project_without_switching_the_active_one(clock, writer):
    clock.set_project(KITCHEN, "anna", at(0))
    clock.tick(at(10), idle(0))
    clock.attribute((CLAUDE, "anna"), at(10))
    clock.tick(at(14), idle(0))
    clock.attribute(None, at(14))  # the trace is stale: back to the active project
    clock.tick(at(17), idle(0))
    clock.tick(at(20), idle(0))
    clock.stop(at(20))
    assert [(p, s.start, s.duration, s.note) for p, _person, s in writer.written] == [
        (KITCHEN, time(9, 0), timedelta(minutes=10), ""),
        (CLAUDE, time(9, 10), timedelta(minutes=4), ck.TRACE_NOTE),
        (KITCHEN, time(9, 14), timedelta(minutes=6), "")]
    assert clock.project == KITCHEN
    assert clock.view(at(20))["project"] == KITCHEN


def test_a_trace_is_no_input(clock, writer):
    # Paused: a trace that comes or goes does not start the clock; the next input does,
    # and counts to the trace's project while it is fresh.
    clock.set_project(KITCHEN, "anna", at(0))
    clock.tick(at(10), idle(10))
    assert clock.state == "paused"
    clock.attribute((CLAUDE, "anna"), at(11))
    assert clock.state == "paused"
    clock.tick(at(12), idle(0))
    clock.tick(at(14), idle(0))
    clock.stop(at(14))
    assert [(p, s.start) for p, _person, s in writer.written][-1] == (CLAUDE, time(9, 12))


def test_the_same_trace_again_changes_nothing(clock, writer):
    clock.set_project(KITCHEN, "anna", at(0))
    clock.attribute((CLAUDE, "anna"), at(0.5))  # half a minute in the kitchen: a glance
    clock.attribute((CLAUDE, "anna"), at(3))
    clock.stop(at(5))
    assert [(p, s.duration) for p, _person, s in writer.written] == [(CLAUDE, timedelta(minutes=4.5))]


def test_a_trace_into_a_project_the_clock_cannot_write_is_not_counted(clock, writer):
    # (None, ""): a project outside the clock's root; adding the past fills it in later.
    clock.set_project(KITCHEN, "anna", at(0))
    clock.attribute((None, ""), at(5))
    clock.tick(at(9), idle(0))
    clock.attribute(None, at(9))
    clock.stop(at(12))
    assert [(p, s.start, s.duration) for p, _person, s in writer.written] == [
        (KITCHEN, time(9, 0), timedelta(minutes=5)), (KITCHEN, time(9, 9), timedelta(minutes=3))]


def test_a_running_trace_stretch_survives_a_crash(writer, tmp_path):
    first = ck.Clock(writer=writer, store=tmp_path / "clock.json")
    first.set_project(KITCHEN, "anna", at(0))
    first.attribute((CLAUDE, "anna"), at(1))
    first.tick(at(3), idle(0))
    first._save(force=True)
    second = ck.Clock(writer=writer, store=tmp_path / "clock.json")
    second.recover(at(30))
    assert [(p, s.duration, s.note) for p, _person, s in writer.written][-1] == (
        CLAUDE, timedelta(minutes=2), ck.TRACE_NOTE)


# --- the buffer: the active project holds only a while after a sign of work (4.7) -------------

BUFFER = Path("/p/Puffer")


@pytest.fixture
def held(writer, tmp_path):
    return ck.Clock(writer=writer, store=tmp_path / "clock.json",
                    settings=ck.ClockSettings(hold=minutes(15), buffer=BUFFER))


def _rows(writer):
    return [(p, s.start, s.duration, s.kind, s.note) for p, _person, s in writer.written]


def _ticks(clock, start, end):
    for m in range(start, end + 1):
        clock.tick(at(m), idle(0))


def test_without_a_sign_of_work_the_minutes_go_to_the_buffer(held, writer):
    held.set_project(KITCHEN, "anna", at(0))  # choosing it is a sign
    _ticks(held, 1, 25)
    held.stop(at(25))
    assert _rows(writer) == [
        (KITCHEN, time(9, 0), minutes(15), "auto", ""),
        (BUFFER, time(9, 15), minutes(10), "auto", ck.BUFFER_NOTE.format(project="Küche"))]
    assert held.project == KITCHEN  # the Headline stays as it is


def test_a_trace_in_the_active_project_is_a_sign(held, writer):
    held.set_project(KITCHEN, "anna", at(0))
    held.attribute((KITCHEN, "anna"), at(10))
    _ticks(held, 11, 20)
    held.attribute(None, at(20))
    _ticks(held, 21, 40)
    held.stop(at(40))
    assert [(p, s.start, s.duration) for p, _person, s in writer.written] == [
        (KITCHEN, time(9, 0), minutes(10)), (KITCHEN, time(9, 10), minutes(10)),
        (KITCHEN, time(9, 20), minutes(15)), (BUFFER, time(9, 35), minutes(5))]


def test_a_trace_elsewhere_is_no_sign_for_the_active_project(held, writer):
    held.set_project(KITCHEN, "anna", at(0))
    held.attribute((CLAUDE, "anna"), at(5))
    _ticks(held, 6, 30)
    held.attribute(None, at(30))
    _ticks(held, 31, 33)
    held.stop(at(33))
    assert [(p, s.start, s.duration) for p, _person, s in writer.written] == [
        (KITCHEN, time(9, 0), minutes(5)), (CLAUDE, time(9, 5), minutes(25)), (BUFFER, time(9, 30), minutes(3))]


def test_choosing_a_project_ends_the_buffer(held, writer):
    held.set_project(KITCHEN, "anna", at(0))
    _ticks(held, 1, 20)
    held.set_project(HUBER, "anna", at(20))
    _ticks(held, 21, 30)
    held.stop(at(30))
    assert [(p, s.start, s.duration) for p, _person, s in writer.written] == [
        (KITCHEN, time(9, 0), minutes(15)), (BUFFER, time(9, 15), minutes(5)), (HUBER, time(9, 20), minutes(10))]


def test_started_by_hand_it_is_never_buffered(held, writer):
    held.set_project(KITCHEN, "anna", at(0))
    held.stop(at(0.5))
    held.start(at(1))
    _ticks(held, 2, 40)
    held.stop(at(40))
    assert [(p, s.kind, s.duration) for p, _person, s in writer.written] == [(KITCHEN, "manual", minutes(39))]


def test_after_a_long_pause_the_time_goes_to_the_buffer_until_a_sign(held, writer):
    held.set_project(KITCHEN, "anna", at(0))
    _ticks(held, 1, 5)
    held.tick(at(12), idle(7))  # paused at 9:05
    assert held.state == "paused"
    held.tick(at(60), idle(0))  # back after lunch: no sign of what for
    _ticks(held, 61, 70)
    held.stop(at(70))
    assert [(p, s.start, s.duration) for p, _person, s in writer.written] == [
        (KITCHEN, time(9, 0), minutes(5)), (BUFFER, time(10, 0), minutes(10))]


def test_without_a_hold_the_active_project_holds_forever(clock, writer):
    clock.set_project(KITCHEN, "anna", at(0))
    _ticks(clock, 1, 60)
    clock.stop(at(60))
    assert [(p, s.duration) for p, _person, s in writer.written] == [(KITCHEN, minutes(60))]


# --- how sure the clock is: the traffic light (4.8) -------------------------------------------

def test_standing_is_grey(held):
    assert held.certainty(at(0)) == "grey"
    held.set_project(KITCHEN, "anna", at(0))
    held.stop(at(1))
    assert held.certainty(at(2)) == "grey"


def test_the_active_project_turns_orange_then_red(held):
    held.set_project(KITCHEN, "anna", at(0))
    held.tick(at(5), idle(0))
    assert held.certainty(at(5)) == "green"
    held.tick(at(8), idle(0))  # past half the hold
    assert held.certainty(at(8)) == "orange"
    held.tick(at(16), idle(0))  # in the buffer
    assert held.certainty(at(16)) == "red"


def test_a_fresh_trace_is_green_and_grows_orange_with_its_age(held):
    held.set_project(KITCHEN, "anna", at(0))
    held.attribute((CLAUDE, "anna"), at(1), at=at(1))
    held.tick(at(2), idle(0))
    assert held.certainty(at(2)) == "green"
    held.attribute((CLAUDE, "anna"), at(4), at=at(1))  # the same prompt, three minutes old
    held.tick(at(4), idle(0))
    assert held.certainty(at(4)) == "orange"
    held.attribute((CLAUDE, "anna"), at(5), at=at(4.5))  # a new prompt there
    assert held.certainty(at(5)) == "green"


def test_a_video_holding_the_session_awake_is_orange(held):
    held.set_project(KITCHEN, "anna", at(0))
    held.tick(at(2), idle(2), inhibited=True)
    assert held.certainty(at(2)) == "orange"


def test_a_trace_the_clock_cannot_write_is_red(held):
    held.set_project(KITCHEN, "anna", at(0))
    held.attribute((None, ""), at(1), at=at(1))
    assert held.certainty(at(1)) == "red"


def test_without_a_hold_the_active_project_stays_green(clock):
    clock.set_project(KITCHEN, "anna", at(0))
    clock.tick(at(60), idle(0))
    assert clock.certainty(at(60)) == "green"


def test_the_running_stretch_says_where_it_is_booked(held):
    """For the time screen's day ribbon (2026-12-13): where the minutes go just now, since when."""
    assert held.booked() is None
    held.set_project(KITCHEN, "anna", at(0))
    held.attribute((CLAUDE, "anna"), at(3))
    assert held.booked() == (CLAUDE, at(3))
    held.stop(at(5))
    assert held.booked() is None


# --- the dead man's key: Caps Lock twice, "I work here" (2026-12-13) ----------------------------

def test_here_is_a_sign_of_work_in_the_active_project(held, writer):
    held.set_project(KITCHEN, "anna", at(0))
    _ticks(held, 1, 12)
    assert held.certainty(at(12)) == "orange"
    held.here(at(12))
    assert held.certainty(at(12)) == "green"
    _ticks(held, 13, 26)  # the hold begins anew at 9:12: no buffer before 9:27
    held.stop(at(26))
    assert [p for p, _person, _s in writer.written] == [KITCHEN]


def test_here_brings_the_minutes_back_from_the_buffer(held, writer):
    held.set_project(KITCHEN, "anna", at(0))
    _ticks(held, 1, 20)
    held.here(at(20))
    _ticks(held, 21, 25)
    held.stop(at(25))
    assert [(p, s.start, s.duration) for p, _person, s in writer.written] == [
        (KITCHEN, time(9, 0), minutes(15)), (BUFFER, time(9, 15), minutes(5)), (KITCHEN, time(9, 20), minutes(5))]


def test_here_answers_the_question_yes(held):
    held.set_project(KITCHEN, "anna", at(0))
    held.tick(at(6), idle(6), inhibited=True)
    assert held.state == "asks"
    held.here(at(7))
    assert held.state == "runs"


def test_here_does_not_start_a_stopped_clock(held):
    held.set_project(KITCHEN, "anna", at(0))
    held.stop(at(1))
    held.here(at(2))
    assert held.state == "stopped"


# --- a fresh trace counts without an active project too (2026-12-13) ---------------------------

def test_without_an_active_project_a_fresh_trace_counts(clock, writer):
    """Rule 2 comes before rule 3: the Headline at the projects root has no active project, but
    the person writes in Claude in SEITON - those minutes count there."""
    clock.set_project(None, "", at(0))
    assert clock.state == "stands"
    clock.attribute((CLAUDE, "anna"), at(1))
    clock.tick(at(2), idle(0))  # an input
    assert clock.state == "runs"
    clock.tick(at(5), idle(0))
    clock.attribute(None, at(6))  # stale: nothing to count on any more
    assert clock.state == "stands"
    assert [(p, s.start, s.duration, s.note) for p, _person, s in writer.written] == [
        (CLAUDE, time(9, 2), minutes(4), ck.TRACE_NOTE)]


def test_leaving_the_project_while_a_trace_counts_goes_on_counting(clock, writer):
    clock.set_project(KITCHEN, "anna", at(0))
    clock.attribute((CLAUDE, "anna"), at(2))
    clock.tick(at(3), idle(0))
    clock.set_project(None, "", at(5))  # the Headline went to the projects root
    assert clock.state == "runs"
    clock.tick(at(8), idle(0))
    clock.stop(at(8))
    assert [(p, s.start, s.duration) for p, _person, s in writer.written] == [
        (KITCHEN, time(9, 0), minutes(2)), (CLAUDE, time(9, 2), minutes(3)), (CLAUDE, time(9, 5), minutes(3))]


def test_a_trace_into_no_writable_project_does_not_start_a_clock_without_project(clock, writer):
    clock.set_project(None, "", at(0))
    clock.attribute((None, ""), at(1))
    clock.tick(at(2), idle(0))
    assert clock.state == "stands" and writer.written == []


def test_stopped_by_hand_stays_stopped_when_the_project_goes(clock):
    clock.set_project(KITCHEN, "anna", at(0))
    clock.stop(at(1))
    clock.set_project(None, "", at(2))
    clock.attribute((CLAUDE, "anna"), at(3))
    clock.tick(at(4), idle(0))
    assert clock.state == "stopped"
