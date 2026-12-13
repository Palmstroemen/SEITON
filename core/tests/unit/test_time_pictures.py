"""The pictures of the overview (core/time_pictures.py, "Designdocument Time.md" 5): a year as
squares, a week as bars stacked by project, a day as a ribbon. No Qt: the numbers only."""

from datetime import date, time, timedelta
from pathlib import Path

from core import time_log as tl
from core import time_pictures as tp

KITCHEN = Path("/p/Küche")
HUBER = Path("/p/Huber")
BUFFER = Path("/p/Puffer")
LEISURE = Path("/p/Freizeit")
SUNDAY = date(2026, 12, 13)


def _entry(project, day, minutes, start=None, kind="auto", note=""):
    return tl.Entry(stretch=tl.Stretch(day=day, start=start, duration=timedelta(minutes=minutes), kind=kind,
                                       note=note), person="anna", project=project)


def test_a_year_is_53_weeks_of_days_ending_this_week():
    entries = [_entry(KITCHEN, SUNDAY, 90), _entry(HUBER, SUNDAY, 30), _entry(KITCHEN, date(2026, 1, 5), 60)]
    days = tp.year(entries, SUNDAY)
    assert len(days) == 53 * 7
    assert days[0]["day"] == (SUNDAY - timedelta(days=SUNDAY.weekday()) - timedelta(weeks=52)).isoformat()
    assert days[0]["week"] == 0 and days[0]["weekday"] == 0
    today = next(d for d in days if d["day"] == SUNDAY.isoformat())
    assert today["minutes"] == 120 and today["week"] == 52 and today["weekday"] == 6
    assert next(d for d in days if d["day"] == "2026-01-05")["minutes"] == 60
    assert all(d["future"] is False for d in days)  # Sunday ends the week: nothing comes after it


def test_the_rest_of_this_week_is_future():
    days = tp.year([], date(2026, 12, 9))  # a Wednesday
    assert [d["future"] for d in days[-7:]] == [False, False, False, True, True, True, True]


def test_a_week_stacks_each_day_by_project():
    monday = date(2026, 12, 7)
    entries = [_entry(KITCHEN, monday, 60), _entry(HUBER, monday, 30), _entry(KITCHEN, monday, 15),
               _entry(BUFFER, date(2026, 12, 9), 20), _entry(KITCHEN, date(2026, 12, 14), 99)]
    week = tp.week(entries, monday)
    assert [d["day"] for d in week] == [(monday + timedelta(days=i)).isoformat() for i in range(7)]
    assert week[0]["minutes"] == 105
    assert [(p["path"], p["minutes"]) for p in week[0]["parts"]] == [(str(KITCHEN), 75), (str(HUBER), 30)]
    assert week[2]["parts"][0]["path"] == str(BUFFER)
    assert week[6]["minutes"] == 0  # the 14th is next week


def test_a_day_is_a_ribbon_of_stretches_and_what_has_no_beginning():
    entries = [_entry(KITCHEN, SUNDAY, 90, start=time(9, 0)), _entry(BUFFER, SUNDAY, 40, start=time(14, 10)),
               _entry(HUBER, SUNDAY, 45), _entry(KITCHEN, SUNDAY - timedelta(days=1), 10, start=time(8, 0))]
    ribbon = tp.day(entries, SUNDAY)
    assert [(s["path"], s["start"], s["minutes"]) for s in ribbon["stretches"]] == [
        (str(KITCHEN), 9 * 60, 90), (str(BUFFER), 14 * 60 + 10, 40)]
    assert [(s["path"], s["minutes"]) for s in ribbon["untimed"]] == [(str(HUBER), 45)]
    assert (ribbon["from"], ribbon["to"]) == (9 * 60, 17 * 60)  # whole hours from the first, at least 8 h


def test_an_empty_day_shows_the_working_hours():
    ribbon = tp.day([], SUNDAY)
    assert ribbon["stretches"] == [] and (ribbon["from"], ribbon["to"]) == (8 * 60, 18 * 60)


def test_a_stretch_over_midnight_ends_at_midnight():
    ribbon = tp.day([_entry(KITCHEN, SUNDAY, 120, start=time(23, 0))], SUNDAY)
    assert ribbon["stretches"][0]["minutes"] == 60 and ribbon["to"] == 24 * 60


def test_each_project_keeps_its_colour():
    assert tp.colour_of(KITCHEN) == tp.colour_of(Path("/p/Küche"))
    assert tp.colour_of(KITCHEN) in tp.PALETTE
    assert tp.colour_of(KITCHEN, own="#123456") == "#123456"  # a project's own colour first


def test_a_project_s_own_colour_is_read_as_scope_reads_it(tmp_path):
    from core.brand import META_DIR
    (tmp_path / "A" / META_DIR).mkdir(parents=True)
    (tmp_path / "A" / META_DIR / "Color.md").write_text("# Color\n\n#ff8800\n")
    (tmp_path / "B" / META_DIR).mkdir(parents=True)
    (tmp_path / "B" / META_DIR / "Project.md").write_text("# Project\nColor: #3366CC\n")
    (tmp_path / "C" / META_DIR).mkdir(parents=True)
    (tmp_path / "C" / META_DIR / "Project.md").write_text("# Project\n")
    assert tp.own_colour(tmp_path / "A") == "#ff8800"
    assert tp.own_colour(tmp_path / "B") == "#3366CC"
    assert tp.own_colour(tmp_path / "C") is None  # not the parent's: each project its own in a stack
    assert tp.own_colour(tmp_path / "nichts") is None
