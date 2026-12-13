"""The clock as the Headline's first widget (core/clock_widget.py; Scope/Designdocument
Headline.md, 3a): it keeps a small ledger of what it counted, writes its view - "Küche · 2:15",
grey when it stands, its question when it asks, the projects worked on last - and takes the
commands the Headline drops."""

import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from core import clock as ck
from core import clock_widget as cw

NOW = datetime(2026, 11, 17, 11, 0)


@pytest.fixture
def ledger(tmp_path):
    return cw.Ledger(tmp_path / "ledger.json")


def test_the_ledger_sums_a_project_per_day(ledger):
    ledger.add(Path("/p/Küche"), NOW.date(), timedelta(minutes=50))
    ledger.add(Path("/p/Küche"), NOW.date(), timedelta(minutes=25))
    ledger.add(Path("/p/Küche"), NOW.date() - timedelta(days=1), timedelta(hours=3))
    assert ledger.on(Path("/p/Küche"), NOW.date()) == timedelta(minutes=75)


def test_the_ledger_is_kept(tmp_path, ledger):
    ledger.add(Path("/p/Küche"), NOW.date(), timedelta(minutes=50))
    ledger.seen(Path("/p/Küche"), NOW)
    again = cw.Ledger(tmp_path / "ledger.json")
    assert again.on(Path("/p/Küche"), NOW.date()) == timedelta(minutes=50)
    assert again.recent() == [Path("/p/Küche")]


def test_the_projects_worked_on_last_come_first(ledger):
    ledger.seen(Path("/p/Auto"), NOW - timedelta(hours=3))
    ledger.seen(Path("/p/Dachboden"), NOW - timedelta(hours=2))
    ledger.seen(Path("/p/Küche"), NOW - timedelta(hours=1))
    ledger.seen(Path("/p/Auto"), NOW)
    assert ledger.recent() == [Path("/p/Auto"), Path("/p/Küche"), Path("/p/Dachboden")]


def test_old_days_and_many_projects_are_forgotten(ledger):
    for i in range(30):
        ledger.seen(Path(f"/p/P{i}"), NOW - timedelta(minutes=30 - i))
    ledger.add(Path("/p/P29"), NOW.date() - timedelta(days=40), timedelta(hours=1))
    assert len(ledger.recent()) == cw.KEEP_PROJECTS
    assert ledger.on(Path("/p/P29"), NOW.date() - timedelta(days=40)) == timedelta(0)


def _clock(tmp_path, ledger):
    return ck.Clock(writer=cw.counting(lambda p, person, s: None, ledger), store=tmp_path / "c.json")


def test_what_the_clock_writes_goes_into_the_ledger(tmp_path, ledger):
    clock = _clock(tmp_path, ledger)
    clock.set_project(Path("/p/Küche"), "Oliver", NOW - timedelta(minutes=40))
    clock.set_project(Path("/p/Huber"), "Oliver", NOW)
    assert ledger.on(Path("/p/Küche"), NOW.date()) == timedelta(minutes=40)


def test_the_view_while_it_runs(tmp_path, ledger):
    clock = _clock(tmp_path, ledger)
    ledger.add(Path("/p/Küche"), NOW.date(), timedelta(hours=2))
    clock.set_project(Path("/p/Küche"), "Oliver", NOW - timedelta(minutes=15))
    view = cw.render(clock, ledger, NOW, language="de")
    assert view["text"] == "Küche · 2:15" and view["state"] == "active"
    assert "question" not in view


def test_the_view_while_it_stands_is_calm(tmp_path, ledger):
    clock = _clock(tmp_path, ledger)
    clock.set_project(Path("/p/Küche"), "Oliver", NOW - timedelta(minutes=15))
    clock.stop(NOW)
    view = cw.render(clock, ledger, NOW, language="de")
    assert view["state"] == "calm" and view["text"] == "Küche · 0:15 · gestoppt"


def test_without_a_project(tmp_path, ledger):
    view = cw.render(_clock(tmp_path, ledger), ledger, NOW, language="en")
    assert view["state"] == "calm" and view["text"] == "No project"


def test_while_it_asks_the_question(tmp_path, ledger):
    clock = _clock(tmp_path, ledger)
    clock.set_project(Path("/p/Küche"), "Oliver", NOW - timedelta(minutes=10))
    clock.state = "asks"
    view = cw.render(clock, ledger, NOW, language="de")
    assert view["state"] == "asking"
    assert view["question"]["text"] == "Arbeitest du noch an Küche?"
    assert [a["id"] for a in view["question"]["answers"]] == ["yes", "no"]


def test_the_projects_worked_on_last_with_their_time_today(tmp_path, ledger):
    clock = _clock(tmp_path, ledger)
    for name, minutes in (("Auto", 20), ("Dachboden", 160), ("Küche", 150)):
        ledger.add(Path(f"/p/{name}"), NOW.date(), timedelta(minutes=minutes))
        ledger.seen(Path(f"/p/{name}"), NOW - timedelta(minutes=200 - minutes))
    items = cw.render(clock, ledger, NOW, language="de")["items"]
    assert [i["text"] for i in items] == ["Dachboden · 2:40", "Küche · 2:30", "Auto · 0:20"]
    assert items[0]["path"] == "/p/Dachboden"


def test_the_view_file_is_what_the_headline_reads(tmp_path, ledger, monkeypatch):
    from apps.Headline import widgets

    folder = tmp_path / "seiton-clock"
    cw.write_view(folder, cw.render(_clock(tmp_path, ledger), ledger, NOW, language="en"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    widgets.widgets_dir().mkdir(parents=True)
    (widgets.widgets_dir() / "clock.json").write_text(json.dumps(cw.registration(folder, ["seiton-time"])))
    [shown] = widgets.shown()
    assert shown["text"] == "No project" and shown["state"] == "calm"


def test_the_commands_dropped_are_taken_once_in_order(tmp_path):
    commands = tmp_path / "seiton-clock" / "commands"
    commands.mkdir(parents=True)
    for stamp, name in ((2, "stop"), (1, "yes"), (3, "rm"), (4, "start")):
        (commands / f"{stamp}-{name}").write_text("")
    assert cw.take_commands(tmp_path / "seiton-clock") == ["yes", "stop", "start"]
    assert list(commands.iterdir()) == []
    assert cw.take_commands(tmp_path / "seiton-clock") == []


def test_a_command_moves_the_clock(tmp_path, ledger):
    clock = _clock(tmp_path, ledger)
    clock.set_project(Path("/p/Küche"), "Oliver", NOW - timedelta(minutes=10))
    cw.obey(clock, "stop", NOW)
    assert clock.state == "stopped"
    cw.obey(clock, "start", NOW)
    assert clock.state == "runs"
    clock.state = "asks"
    cw.obey(clock, "yes", NOW)
    assert clock.state == "runs"


# --- the time shown beside the projects worked on last (decided 2026-11-17: in all, settable) --

def _file(tmp_path, project, rows):
    from core import time_log as tl
    for day, minutes in rows:
        tl.add(project, "Oliver", tl.Stretch(day=day, start=None, duration=timedelta(minutes=minutes),
                                            kind="manual"), language="de")


@pytest.fixture
def projects(tmp_path):
    folders = {}
    for name in ("Küche", "Dachboden"):
        folder = tmp_path / "Projekte" / name
        folder.mkdir(parents=True)
        folders[name] = folder
    monday = NOW.date() - timedelta(days=NOW.weekday())
    _file(tmp_path, folders["Küche"], [(NOW.date() - timedelta(days=40), 600), (monday, 60), (NOW.date(), 30)])
    _file(tmp_path, folders["Dachboden"], [(NOW.date() - timedelta(days=3), 760)])
    return folders


def test_in_all_from_the_projects_time_file(projects, ledger):
    spent = cw.spent_from(lambda project, person: cw.tl.time_file(project, person))
    assert spent(projects["Küche"], "Oliver", "total", NOW.date()) == timedelta(minutes=690)
    assert spent(projects["Küche"], "Oliver", "today", NOW.date()) == timedelta(minutes=30)
    assert NOW.weekday() == 1  # a Tuesday: Monday's hour and today's half belong to the week
    assert spent(projects["Küche"], "Oliver", "week", NOW.date()) == timedelta(minutes=90)


def test_no_file_no_time(tmp_path, ledger):
    spent = cw.spent_from(lambda project, person: cw.tl.time_file(project, person))
    assert spent(tmp_path / "Nichts", "Oliver", "total", NOW.date()) == timedelta(0)


def test_the_list_shows_the_time_in_all(tmp_path, projects, ledger):
    clock = _clock(tmp_path, ledger)
    ledger.seen(projects["Küche"], NOW - timedelta(hours=2), "Oliver")
    ledger.seen(projects["Dachboden"], NOW - timedelta(hours=1), "Oliver")
    spent = cw.spent_from(lambda project, person: cw.tl.time_file(project, person))
    items = cw.render(clock, ledger, NOW, language="de", spent=spent, shows="total")["items"]
    assert [i["text"] for i in items] == ["Dachboden · 12:40", "Küche · 11:30"]


def test_the_running_stretch_counts_too(tmp_path, projects, ledger):
    clock = _clock(tmp_path, ledger)
    ledger.seen(projects["Küche"], NOW, "Oliver")
    clock.set_project(projects["Küche"], "Oliver", NOW - timedelta(minutes=10))
    spent = cw.spent_from(lambda project, person: cw.tl.time_file(project, person))
    items = cw.render(clock, ledger, NOW, language="de", spent=spent, shows="total")["items"]
    assert items[0]["text"] == "Küche · 11:40"


def test_what_the_list_shows_is_a_setting():
    from core.settings import SETTINGS
    kind, default, allowed = SETTINGS["Time/recentShows"]
    assert default == "total" and allowed == {"total", "week", "today"}


# --- seconds: the Headline counts on between the clock's views (2026-11-17) --------------------

def test_while_it_runs_a_counter_the_headline_counts_on(tmp_path, ledger):
    clock = _clock(tmp_path, ledger)
    ledger.add(Path("/p/Küche"), NOW.date(), timedelta(hours=2))
    clock.set_project(Path("/p/Küche"), "Oliver", NOW - timedelta(minutes=15, seconds=7))
    view = cw.render(clock, ledger, NOW, language="de")
    assert view["counter"]["prefix"] == "Küche · "
    # where today's time would be naught: now minus 2:15:07
    assert NOW.timestamp() - view["counter"]["since"] == pytest.approx(2 * 3600 + 15 * 60 + 7)


def test_standing_no_counter(tmp_path, ledger):
    clock = _clock(tmp_path, ledger)
    clock.set_project(Path("/p/Küche"), "Oliver", NOW - timedelta(minutes=15))
    clock.stop(NOW)
    assert "counter" not in cw.render(clock, ledger, NOW, language="de")


def test_stopped_by_hand_says_so_a_pause_does_not(tmp_path, ledger):
    # Z8 (review 2026-11-18): after "Stop" the line looked as in a pause - one forgot it and
    # worked for hours without counting.
    clock = _clock(tmp_path, ledger)
    clock.set_project(Path("/p/Küche"), "Oliver", NOW - timedelta(minutes=20))
    clock.stop(NOW)
    view = cw.render(clock, ledger, NOW, language="de")
    assert view["text"].endswith("· gestoppt") and view["state"] == "calm" and view["clock"] == "stopped"
    assert "Start" in view["tooltip"]
    clock = _clock(tmp_path / "b", ledger)
    clock.set_project(Path("/p/Küche"), "Oliver", NOW - timedelta(minutes=20))
    clock.tick(NOW, timedelta(minutes=10))  # a pause
    view = cw.render(clock, ledger, NOW, language="de")
    assert "gestoppt" not in view["text"] and view["clock"] == "paused"


# --- its project once (2026-11-18): the Headline shows the project already at the left; in it,
# the clock shows only the time (apps/Headline/widgets.py, project and short) -------------------

def test_the_view_says_its_project_and_a_short_text_without_it(tmp_path, ledger):
    clock = _clock(tmp_path, ledger)
    ledger.add(Path("/p/Küche"), NOW.date(), timedelta(hours=2))
    clock.set_project(Path("/p/Küche"), "Oliver", NOW - timedelta(minutes=15))
    view = cw.render(clock, ledger, NOW, language="de")
    assert view["project"] == "/p/Küche" and view["short"] == "2:15"
    assert view["counter"]["shortPrefix"] == ""


def test_the_short_text_keeps_stopped(tmp_path, ledger):
    clock = _clock(tmp_path, ledger)
    clock.set_project(Path("/p/Küche"), "Oliver", NOW - timedelta(minutes=15))
    clock.stop(NOW)
    view = cw.render(clock, ledger, NOW, language="de")
    assert view["short"] == "0:15 · gestoppt"


def test_without_a_project_no_short_text(tmp_path, ledger):
    view = cw.render(_clock(tmp_path, ledger), ledger, NOW, language="en")
    assert "project" not in view and "short" not in view


# --- a stopwatch in the CWD's tab (2026-11-18): the time only in the tooltip, as a duration -----

def test_the_clock_shows_as_a_stopwatch(tmp_path, ledger):
    view = cw.render(_clock(tmp_path, ledger), ledger, NOW, language="de")
    assert view["icon"] == "stopwatch" and "warn" not in view


def test_while_it_runs_the_tooltip_says_the_time_as_a_duration(tmp_path, ledger):
    clock = _clock(tmp_path, ledger)
    ledger.add(Path("/p/Küche"), NOW.date(), timedelta(hours=2))
    clock.set_project(Path("/p/Küche"), "Oliver", NOW - timedelta(minutes=15))
    assert cw.render(clock, ledger, NOW, language="de")["tooltip"] == "Küche: heute 2:15 h"
    assert cw.render(clock, ledger, NOW, language="en")["tooltip"] == "Küche: 2:15 h today"


def test_stopped_by_hand_it_warns_and_says_why(tmp_path, ledger):
    clock = _clock(tmp_path, ledger)
    clock.set_project(Path("/p/Küche"), "Oliver", NOW - timedelta(minutes=15))
    clock.stop(NOW)
    view = cw.render(clock, ledger, NOW, language="de")
    assert view["warn"] is True
    assert view["tooltip"] == "Küche: heute 0:15 h\n" + cw._words("de")["stoppedTip"]


def test_the_short_tooltip_leaves_the_project_out(tmp_path, ledger):
    # In its project the Headline names it right beside the stopwatch (2026-11-18).
    clock = _clock(tmp_path, ledger)
    ledger.add(Path("/p/Küche"), NOW.date(), timedelta(hours=2))
    clock.set_project(Path("/p/Küche"), "Oliver", NOW - timedelta(minutes=15))
    assert cw.render(clock, ledger, NOW, language="de")["shortTooltip"] == "heute 2:15 h"
    assert cw.render(clock, ledger, NOW, language="en")["shortTooltip"] == "2:15 h today"
    clock.stop(NOW)
    view = cw.render(clock, ledger, NOW, language="de")
    assert view["shortTooltip"] == "heute 2:15 h\n" + cw._words("de")["stoppedTip"]


def test_its_registration_names_the_stopwatch():
    # So the Headline shows it greyed while no clock runs (2026-11-18): the way to the time screen.
    assert cw.registration(Path("/run/user/1/seiton-clock"), ["seiton-time"])["icon"] == "stopwatch"


def test_the_view_says_how_sure_the_clock_is(tmp_path, ledger):
    """The traffic light (Designdocument Time.md, 4.8): the time screen colours its dial."""
    clock = ck.Clock(writer=cw.counting(lambda p, person, s: None, ledger), store=tmp_path / "c.json",
                     settings=ck.ClockSettings(hold=timedelta(minutes=15), buffer=Path("/p/Puffer")))
    t0 = datetime(2026, 12, 13, 9, 0)
    clock.set_project(Path("/p/Küche"), "anna", t0)
    view = cw.render(clock, ledger, t0, language="de")
    assert view["light"] == "green" and view["lightText"] == ""
    clock.tick(t0 + timedelta(minutes=16), timedelta(0))
    view = cw.render(clock, ledger, t0 + timedelta(minutes=16), language="de")
    assert view["light"] == "red" and "Puffer" in view["lightText"]
    clock.stop(t0 + timedelta(minutes=17))
    assert cw.render(clock, ledger, t0 + timedelta(minutes=17), language="de")["light"] == "grey"


def test_the_view_says_where_the_running_stretch_goes(tmp_path, ledger):
    clock = _clock(tmp_path, ledger)
    t0 = datetime(2026, 12, 13, 9, 0)
    clock.set_project(Path("/p/Küche"), "anna", t0)
    view = cw.render(clock, ledger, t0 + timedelta(minutes=5), language="de")
    assert view["booked"] == {"project": "/p/Küche", "since": t0.timestamp()}
    clock.stop(t0 + timedelta(minutes=6))
    assert "booked" not in cw.render(clock, ledger, t0 + timedelta(minutes=6), language="de")


def test_here_is_a_command_of_the_clock(tmp_path, ledger):
    clock = _clock(tmp_path, ledger)
    t0 = datetime(2026, 12, 13, 9, 0)
    (tmp_path / "w" / "commands").mkdir(parents=True)
    (tmp_path / "w" / "commands" / "1-here").write_text("")
    assert cw.take_commands(tmp_path / "w") == ["here"]
    seen = []
    clock.here = lambda now: seen.append(now)
    cw.obey(clock, "here", t0)
    assert seen == [t0]


def test_without_an_active_project_the_view_names_where_a_trace_books(tmp_path, ledger):
    clock = _clock(tmp_path, ledger)
    t0 = datetime(2026, 12, 13, 9, 0)
    clock.set_project(None, "", t0)
    clock.attribute((Path("/p/SEITON"), "anna"), t0)
    clock.tick(t0 + timedelta(minutes=1), timedelta(0))
    view = cw.render(clock, ledger, t0 + timedelta(minutes=3), language="de")
    assert view["text"].startswith("SEITON · ") and view["state"] == "active"
