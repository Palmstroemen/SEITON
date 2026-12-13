"""Adding the past from traces (Designdocument Time.md, 4.6 and 4.9): the person's prompts in the
Claude transcripts give time and folder; the time between two prompts goes to the project of the
second, at most the hold time; what the time files already hold is not counted again."""

import json
from datetime import date, datetime, time, timedelta

import pytest

from core import time_log, time_traces
from core.time_traces import Prompt

H = timedelta(minutes=5)


def _project(path):
    (path / ".seiton").mkdir(parents=True)
    (path / ".seiton" / "Project.md").write_text("# SEITON Project\n", encoding="utf-8")
    return path


def _at(text):
    return datetime.fromisoformat(text).astimezone()


def _line(kind="user", at="2026-11-18T10:00:00", cwd="/x", uuid="u1", origin="human",
          content="hallo", sidechain=False):
    record = {"type": kind, "uuid": uuid, "timestamp": _at(at).isoformat(), "cwd": cwd,
              "isSidechain": sidechain, "message": {"role": kind, "content": content}}
    if origin is not None:
        record["origin"] = {"kind": origin}
    return json.dumps(record)


# --- reading the transcripts ----------------------------------------------------------------

def test_only_the_persons_own_prompts(tmp_path):
    folder = tmp_path / "claude" / "-p"
    folder.mkdir(parents=True)
    tool_result = [{"type": "tool_result", "tool_use_id": "t", "content": "ok"}]
    (folder / "s.jsonl").write_text("\n".join([
        _line(uuid="a", at="2026-11-18T10:00:00", cwd="/w"),
        _line(uuid="b", kind="assistant", at="2026-11-18T10:01:00", cwd="/w"),
        _line(uuid="c", at="2026-11-18T10:02:00", cwd="/w", content=tool_result),
        _line(uuid="d", at="2026-11-18T10:03:00", cwd="/w", origin="peer"),
        _line(uuid="e", at="2026-11-18T10:04:00", cwd="/w", sidechain=True),
        _line(uuid="f", at="2026-11-18T10:05:00", cwd="/w", origin=None,
              content=[{"type": "text", "text": "mehr"}]),
        "not json",
    ]) + "\n", encoding="utf-8")
    prompts = time_traces.claude_prompts(tmp_path / "claude")
    assert [p.at for p in prompts] == [_at("2026-11-18T10:00:00"), _at("2026-11-18T10:05:00")]
    assert all(p.folder.as_posix() == "/w" for p in prompts)


def test_a_prompt_in_two_transcripts_counts_once(tmp_path):
    # A forked session copies the conversation it came from.
    folder = tmp_path / "claude" / "-p"
    folder.mkdir(parents=True)
    for name in ("a.jsonl", "b.jsonl"):
        (folder / name).write_text(_line(uuid="same", cwd="/w") + "\n", encoding="utf-8")
    assert len(time_traces.claude_prompts(tmp_path / "claude")) == 1


def test_no_transcripts_no_prompts(tmp_path):
    assert time_traces.claude_prompts(tmp_path / "nothing") == []


# --- from prompts to stretches --------------------------------------------------------------

def _p(at, folder):
    return Prompt(_at(at), folder)


def test_the_time_before_a_prompt_goes_to_its_folder_at_most_the_hold_time(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    prompts = [_p("2026-11-18T10:00:00", a), _p("2026-11-18T10:03:00", b),
               _p("2026-11-18T10:30:00", a)]
    pieces = time_traces.pieces(prompts, hold=H)
    assert pieces == [(_at("2026-11-18T10:00:00"), timedelta(minutes=3), b),
                      (_at("2026-11-18T10:25:00"), timedelta(minutes=5), a)]


def test_the_first_prompt_has_nothing_before_it(tmp_path):
    assert time_traces.pieces([_p("2026-11-18T10:00:00", tmp_path)], hold=H) == []


# --- folders and projects -------------------------------------------------------------------

def test_a_folder_goes_to_the_nearest_project_above(tmp_path):
    outer = _project(tmp_path / "Dokumente")
    inner = _project(outer / "SEITON")
    (inner / "apps" / "Time").mkdir(parents=True)
    assert time_traces.project_for(inner / "apps" / "Time") == inner
    assert time_traces.project_for(tmp_path / "elsewhere") is None


def test_a_moved_folder_is_followed(tmp_path):
    new = _project(tmp_path / "SEITON")
    moved = {tmp_path / "MyOS": new}
    assert time_traces.project_for(tmp_path / "MyOS" / "core", moved=moved) == new
    # Without the hint the folder that is gone would land in the project above, or nowhere.
    assert time_traces.project_for(tmp_path / "MyOS" / "core") is None


# --- the plan -------------------------------------------------------------------------------

def test_one_row_per_day_and_project(tmp_path):
    a, b = _project(tmp_path / "a"), _project(tmp_path / "b")
    prompts = [_p("2026-11-18T10:00:00", a), _p("2026-11-18T10:04:00", a),
               _p("2026-11-18T10:06:00", b), _p("2026-11-18T10:09:00", a),
               _p("2026-11-19T09:00:00", b), _p("2026-11-19T09:02:00", b)]
    plan = time_traces.plan(prompts, hold=H, person_of=lambda project: "oliver")
    rows = {(r.project.name, r.day): r.duration for r in plan.rows}
    assert rows == {("a", date(2026, 11, 18)): timedelta(minutes=7),
                    ("b", date(2026, 11, 18)): timedelta(minutes=2),
                    ("b", date(2026, 11, 19)): timedelta(minutes=7)}  # 5 before the day's first
    row = plan.rows[0]
    stretch = row.stretch
    assert stretch.start is None and stretch.kind == "added"
    assert stretch.note == time_traces.NOTE
    assert row.person == "oliver"


def test_midnight_splits(tmp_path):
    a = _project(tmp_path / "a")
    prompts = [_p("2026-11-18T23:57:00", a), _p("2026-11-19T00:02:00", a)]
    plan = time_traces.plan(prompts, hold=H, person_of=lambda project: "oliver")
    assert {r.day: r.duration for r in plan.rows} == {date(2026, 11, 18): timedelta(minutes=3),
                                                     date(2026, 11, 19): timedelta(minutes=2)}


def test_what_the_files_already_hold_is_not_counted_again(tmp_path):
    a, b = _project(tmp_path / "a"), _project(tmp_path / "b")
    # The clock counted 10:00-10:30 into b (it was preset), so prompts in a then are left out
    # here: they are the clock's minutes, to be given anew in their own step.
    time_log.add(b, "oliver", time_log.Stretch(day=date(2026, 11, 18), start=time(10, 0),
                                               duration=timedelta(minutes=30), kind="auto"),
                 language="de")
    prompts = [_p("2026-11-18T10:00:00", a), _p("2026-11-18T10:04:00", a),
               _p("2026-11-18T10:28:00", a), _p("2026-11-18T10:33:00", a)]
    plan = time_traces.plan(prompts, hold=H, person_of=lambda project: "oliver", also=[b])
    assert [(r.project.name, r.duration) for r in plan.rows] == [("a", timedelta(minutes=3))]
    assert plan.counted_already == timedelta(minutes=11)


def test_rows_already_added_from_traces_are_not_added_again(tmp_path):
    a = _project(tmp_path / "a")
    prompts = [_p("2026-11-18T10:00:00", a), _p("2026-11-18T10:04:00", a)]
    time_log.add(a, "oliver", time_log.Stretch(day=date(2026, 11, 18), start=None,
                                               duration=timedelta(minutes=4), kind="added",
                                               note=time_traces.NOTE), language="de")
    plan = time_traces.plan(prompts, hold=H, person_of=lambda project: "oliver")
    assert plan.rows == [] and plan.added_already == [(a, date(2026, 11, 18))]


def test_folders_without_a_project_are_told(tmp_path):
    loose = tmp_path / "loose"
    prompts = [_p("2026-11-18T10:00:00", loose), _p("2026-11-18T10:04:00", loose)]
    plan = time_traces.plan(prompts, hold=H, person_of=lambda project: "oliver")
    assert plan.rows == []
    assert plan.without_project == {loose: timedelta(minutes=4)}


def test_under_a_minute_is_no_row(tmp_path):
    a = _project(tmp_path / "a")
    prompts = [_p("2026-11-18T10:00:00", a), _p("2026-11-18T10:00:40", a)]
    assert time_traces.plan(prompts, hold=H, person_of=lambda project: "o").rows == []


def test_since_and_until(tmp_path):
    a = _project(tmp_path / "a")
    prompts = [_p("2026-11-17T10:00:00", a), _p("2026-11-17T10:03:00", a),
               _p("2026-11-18T10:00:00", a), _p("2026-11-18T10:03:00", a)]
    plan = time_traces.plan(prompts, hold=H, person_of=lambda project: "o",
                            since=date(2026, 11, 18))
    assert [r.day for r in plan.rows] == [date(2026, 11, 18)]


def test_the_hold_time_must_be_sensible():
    with pytest.raises(ValueError):
        time_traces.pieces([], hold=timedelta(0))


# --- writing --------------------------------------------------------------------------------

def _two_projects(tmp_path):
    outer = _project(tmp_path / "Dokumente")
    a, b = _project(outer / "a"), _project(outer / "b")
    prompts = [_p("2026-11-18T10:00:00", a), _p("2026-11-18T10:04:00", a),
               _p("2026-11-18T10:06:00", b), _p("2026-11-19T09:00:00", a)]
    return outer, a, b, prompts


def test_writing_puts_each_row_into_the_persons_file(tmp_path):
    _outer, a, b, prompts = _two_projects(tmp_path)
    plan = time_traces.plan(prompts, hold=H, person_of=lambda project: "oliver")
    written = time_traces.write(plan, language="de")
    assert sorted(written) == [time_log.time_file(a, "oliver"), time_log.time_file(b, "oliver")]
    held = time_log.read(time_log.time_file(a, "oliver")).stretches
    assert [(s.day, s.duration, s.kind, s.start, s.note) for s in held] == [
        (date(2026, 11, 18), timedelta(minutes=4), "added", None, time_traces.NOTE),
        (date(2026, 11, 19), timedelta(minutes=5), "added", None, time_traces.NOTE)]


def test_writing_again_adds_nothing(tmp_path):
    _outer, a, _b, prompts = _two_projects(tmp_path)
    person = lambda project: "oliver"  # noqa: E731
    time_traces.write(time_traces.plan(prompts, hold=H, person_of=person), language="de")
    again = time_traces.plan(prompts, hold=H, person_of=person)
    assert again.rows == [] and len(again.added_already) == 3
    assert time_traces.write(again, language="de") == []


def test_what_is_written_into_a_child_counts_in_its_parent(tmp_path):
    # One row per project, the nearest; the parent shows it by collecting its children.
    outer, _a, _b, prompts = _two_projects(tmp_path)
    time_traces.write(time_traces.plan(prompts, hold=H, person_of=lambda p: "oliver"), language="de")
    assert not time_log.time_file(outer, "oliver").exists()
    assert time_log.total(time_log.collect(outer)) == timedelta(minutes=11)
