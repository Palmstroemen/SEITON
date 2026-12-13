"""The time screen (apps/Time/model.py; Designdocument Time.md, 5): Now, Entries, Overview - the
time tracking's own window, with the person's own rights. No Qt here; its window only draws it.
It talks to the running clock as the Headline does: it reads the clock's view and drops
commands (core/clock_widget.py)."""

import json
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest

from core import clock_sources as cs
from core import clock_widget as cw
from core.clock_sources import read_active
from core import time_log as tl
from core.brand import META_DIR, env_name

TODAY = date(2026, 11, 17)


def _project(path: Path) -> Path:
    (path / META_DIR).mkdir(parents=True, exist_ok=True)
    (path / META_DIR / "Project.md").write_text("# SEITON Project\n")
    return path


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv(env_name("ACL_USER"), "Oliver")
    root = _project(tmp_path / "Projekte")
    haus = _project(root / "Haus")
    kueche = _project(haus / "Küche")
    for project, person, day, minutes in ((haus, "Oliver", TODAY, 30), (kueche, "Oliver", TODAY, 90),
                                          (kueche, "Oliver", TODAY - timedelta(days=40), 60),
                                          (kueche, "Liesl", TODAY, 45)):
        tl.add(project, person, tl.Stretch(day=day, start=time(9, 0), duration=timedelta(minutes=minutes),
                                           kind="auto"), language="de")
    active = tmp_path / "run" / "seiton" / "active-project.json"
    cs.write_active(active, kueche, "Oliver")
    return {"root": root, "haus": haus, "kueche": kueche, "active": active,
            "widget": tmp_path / "run" / "seiton-clock"}


@pytest.fixture
def model(world):
    from apps.Time.model import TimeModel
    return TimeModel(active=world["active"], widget=world["widget"], today=lambda: TODAY)


def test_now_without_the_clock(model, world):
    now = model.now()
    assert now["project"] == str(world["kueche"]) and now["projectName"] == "Küche"
    assert now["clockRuns"] is False


def test_now_with_the_clock(model, world):
    world["widget"].mkdir(parents=True)
    (world["widget"] / "view.json").write_text(json.dumps({"text": "Küche · 1:30", "state": "active", "items": []}))
    now = model.now()
    assert now["clockRuns"] and now["text"] == "Küche · 1:30" and now["state"] == "active"


def test_start_and_stop_go_to_the_clock(model, world):
    assert model.start() and model.stop()
    names = sorted(p.name.split("-", 1)[1] for p in (world["widget"] / "commands").iterdir())
    assert names == ["start", "stop"]


def test_the_entries_of_the_active_project_newest_first(model):
    rows = model.entries()
    assert [(r["day"], r["minutes"]) for r in rows] == [("2026-11-17", 90), ("2026-10-08", 60)]
    assert rows[0]["start"] == "09:00" and rows[0]["kind"] == "auto"


def test_entries_of_another_project(model, world):
    assert [r["minutes"] for r in model.entries(str(world["haus"]))] == [30]


def test_adding_what_was_done_away(model):
    assert model.add({"day": "2026-11-17", "start": "", "minutes": 90, "note": "Baumarkt"})
    added = model.entries()[0]
    assert added["kind"] == "added" and added["note"] == "Baumarkt" and added["minutes"] == 90


def test_correcting_a_row(model):
    row = model.entries()[0]
    assert model.change(row, {**row, "minutes": 100})
    changed = model.entries()[0]
    assert changed["minutes"] == 100 and changed["kind"] == "corrected"


def test_taking_a_row_away(model):
    assert model.remove(model.entries()[1])
    assert [r["minutes"] for r in model.entries()] == [90]


@pytest.mark.parametrize("row", [
    {"day": "gestern", "start": "", "minutes": 5},
    {"day": "2026-11-17", "start": "25:00", "minutes": 5},
    {"day": "2026-11-17", "start": "", "minutes": -5},
    {"day": "2026-11-17", "start": "", "minutes": 24 * 60 + 1},
])
def test_nonsense_is_not_written(model, row):
    assert not model.add(row)


def test_the_overview_with_the_children(model, world):
    view = model.overview(str(world["haus"]), period="all")
    assert view["total"] == "3:45"
    assert {p["name"]: p["time"] for p in view["byProject"]} == {"Haus": "0:30", "Küche": "3:15"}
    assert {p["name"]: p["time"] for p in view["byPerson"]} == {"Oliver": "3:00", "Liesl": "0:45"}


def test_the_overview_of_a_period_and_a_person(model, world):
    view = model.overview(str(world["haus"]), period="week", person="Oliver")
    assert view["total"] == "2:00"
    view = model.overview(str(world["haus"]), period="month")
    assert view["total"] == "2:45"  # the row of 40 days ago is out


def test_the_overview_is_rounded_as_set(model, world, monkeypatch):
    from core.settings import Settings
    Settings().set("Time/roundStep", "30")
    Settings().set("Time/roundMode", "up")
    view = model.overview(str(world["haus"]), period="all")
    assert view["total"] == "4:00"  # 0:30 + 1:30 + 1:00 + 1:00 (0:45 up to 1:00)


def test_adding_to_a_project_that_is_gone_makes_no_ghost(model, world):
    # X1 (review 2026-11-18): renamed while the active project still names the old place.
    world["kueche"].rename(world["haus"] / "Küche neu")
    assert model.add({"day": "2026-11-17", "start": "", "minutes": 30, "note": "Baumarkt"}) is False
    assert not world["kueche"].exists()


# --- the person's rights under enforce (review 2026-11-18, A7, A14) -------------------------

FIRMA_ACLS = ("# Permissions\n\n"
              "## Everyone\n- /0_Admin/Zeitaufwand/{Self}.md: read, write\n\n"
              "## Chef\n- /*: *\n\n"
              "## Buchhaltung\n- /4_Finanz/: read, write\n\n"
              "# Users\nOliver: Chef\nAnna: Buchhaltung\n")


def _stretch(minutes):
    return tl.Stretch(day=TODAY, start=time(9, 0), duration=timedelta(minutes=minutes), kind="auto")


@pytest.fixture
def firma(tmp_path, monkeypatch):
    monkeypatch.setenv(env_name("ACL_MODE"), "enforce")
    monkeypatch.delenv(env_name("ACL_BACKEND"), raising=False)
    root = _project(tmp_path / "Firma")
    (root / META_DIR / "ACLs.md").write_text(FIRMA_ACLS)
    geheim = _project(root / "Geheimkunde Huber")
    tl.add(root, "Oliver", _stretch(420), language="de")
    tl.add(root, "Anna", _stretch(30), language="de")
    tl.add(geheim, "Oliver", _stretch(120), language="de")
    active = tmp_path / "run" / "seiton" / "active-project.json"
    cs.write_active(active, root, "Anna")
    from apps.Time.model import TimeModel
    return {"root": root, "active": active,
            "model": TimeModel(active=active, widget=tmp_path / "run" / "seiton-clock", today=lambda: TODAY)}


def test_the_overview_shows_only_what_the_person_may_read(firma, monkeypatch):
    # A7: everyone saw every colleague's hours and the hidden subprojects.
    monkeypatch.setenv(env_name("ACL_USER"), "anna")
    view = firma["model"].overview(period="month")
    assert view["byPerson"] == [{"name": "Anna", "time": "0:30"}]
    assert [p["name"] for p in view["byProject"]] == ["Firma"] and view["total"] == "0:30"
    monkeypatch.setenv(env_name("ACL_USER"), "oliver")
    assert {p["name"] for p in firma["model"].overview(period="month")["byPerson"]} == {"Anna", "Oliver"}


def test_without_the_right_to_write_nothing_is_added(firma, monkeypatch):
    # A14: it wrote where Scope and the clock's drive refuse.
    (firma["root"] / META_DIR / "ACLs.md").write_text(
        "# Permissions\n\n## Buchhaltung\n- /4_Finanz/: read, write\n\n# Users\nAnna: Buchhaltung\n")
    monkeypatch.setenv(env_name("ACL_USER"), "anna")
    model = firma["model"]
    assert model.add({"day": "2026-11-17", "start": "", "minutes": 30, "note": "Baumarkt"}) is False
    assert model.change({"day": "2026-11-17", "start": "09:00", "minutes": 30, "kind": "auto", "note": ""},
                        {"day": "2026-11-17", "start": "09:00", "minutes": 45, "kind": "auto", "note": ""}) is False
    assert model.remove({"day": "2026-11-17", "start": "09:00", "minutes": 30, "kind": "auto", "note": ""}) is False
    assert tl.read(tl.time_file(firma["root"], "Anna")).stretches == [_stretch(30)]


def test_with_the_right_to_write_ones_own_file_it_adds(firma, monkeypatch):
    monkeypatch.setenv(env_name("ACL_USER"), "anna")
    assert firma["model"].add({"day": "2026-11-17", "start": "", "minutes": 30, "note": "Baumarkt"}) is True


def test_ones_own_rows_need_the_right_to_read_them(firma, monkeypatch):
    monkeypatch.setenv(env_name("ACL_USER"), "anna")
    assert len(firma["model"].entries()) == 1
    (firma["root"] / META_DIR / "ACLs.md").write_text(
        "# Permissions\n\n## Buchhaltung\n- /4_Finanz/: read, write\n\n# Users\nAnna: Buchhaltung\n")
    assert firma["model"].entries() == []


# --- review 2026-11-18, package 5 ------------------------------------------------------------

def test_conflict_copies_are_not_counted_but_told(model, world):
    # Z2: a copy holds nearly all rows of the original - counted, it doubled the time.
    import shutil
    for project in (world["kueche"], world["haus"]):
        original = tl.time_file(project, "Oliver")
        shutil.copy(original, original.with_name("Oliver (conflicted copy 2026-11-17).md"))
    view = model.overview(str(world["haus"]), period="month")
    assert view["total"] == "2:45"  # 0:30 Haus, 1:30 + 0:45 Küche - nothing twice
    assert view["conflicts"] == 2  # the child's copy too


def test_correcting_an_added_row_keeps_it_added(model, world):
    # Z10: "corrected" is an auto row changed by hand; an added or manual one stays what it was.
    row = {"day": "2026-11-17", "start": "", "minutes": 90, "kind": "added", "note": "Baumarkt"}
    assert model.add(row)
    changed = dict(row, note="Baumarkt Hornbach")
    assert model.change(row, changed)
    kinds = {r["note"]: r["kind"] for r in model.entries()}
    assert kinds["Baumarkt Hornbach"] == "added"


def test_correcting_an_auto_row_makes_it_corrected(model, world):
    auto = [r for r in model.entries() if r["kind"] == "auto"][0]
    assert model.change(auto, dict(auto, minutes=auto["minutes"] + 5))
    assert any(r["kind"] == "corrected" for r in model.entries())


def test_rows_that_cannot_be_read_are_told(model, world):
    # Z11: a row written by hand as "16.11.2026" or "1h30" was missing silently.
    path = tl.time_file(world["kueche"], "Oliver")
    path.write_text(path.read_text() + "| 16.11.2026 | 09:00 | 1h30 | auto | Herd |\n")
    assert model.unreadable() == 1
    assert model.overview(str(world["haus"]), period="all")["unreadable"] == 1


def test_a_file_with_no_readable_row_is_told_too(model, world):
    path = tl.time_file(world["haus"], "Liesl")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(tl.render("Liesl", [], "de") + "| gestern | 9 | lang | auto | |\n")
    assert model.overview(str(world["haus"]), period="all")["unreadable"] == 1


def test_the_projects_to_choose_from_the_active_first_then_the_ones_worked_on_last(world, tmp_path):
    # Z7: without an active project nothing could be added or seen; time for another project
    # only after switching there, which moved the clock too.
    from apps.Time.model import TimeModel
    ledger = cw.Ledger(tmp_path / "ledger.json")
    from datetime import datetime
    ledger.seen(world["haus"], datetime(2026, 11, 17, 9, 0), "Oliver")
    ledger.seen(world["root"] / "Gone", datetime(2026, 11, 17, 10, 0), "Oliver")  # no project now
    ledger.seen(world["kueche"], datetime(2026, 11, 17, 11, 0), "Oliver")
    model = TimeModel(active=world["active"], widget=world["widget"], today=lambda: TODAY,
                      ledger=tmp_path / "ledger.json")
    assert [p["path"] for p in model.projects()] == [str(world["kueche"]), str(world["haus"])]
    assert model.projects()[0]["name"] == "Küche"


def test_adding_to_another_project_with_a_beginning(model, world):
    assert model.add({"day": "2026-11-17", "start": "14:30", "minutes": 45, "note": "Holz"}, str(world["haus"]))
    rows = [r for r in model.entries(str(world["haus"])) if r["note"] == "Holz"]
    assert rows == [dict(rows[0], start="14:30", minutes=45, kind="added")]
    assert read_active(world["active"])[0] == world["kueche"]  # the clock stays where it is


# --- the dial on Now and who is counted (2026-11-18) -------------------------------------------

def _clock_view(world, **view):
    world["widget"].mkdir(parents=True, exist_ok=True)
    (world["widget"] / "view.json").write_text(json.dumps(view))


def test_now_gives_todays_time_and_since_when_it_counts(model, world):
    _clock_view(world, text="Küche · 2:15", short="2:15", state="active", clock="runs",
                counter={"prefix": "Küche · ", "shortPrefix": "", "since": 1000.5})
    now = model.now()
    assert now["todaySeconds"] == 2 * 3600 + 15 * 60 and now["since"] == 1000.5


def test_standing_no_since(model, world):
    _clock_view(world, text="Küche · 0:15 · gestoppt", short="0:15 · gestoppt", state="calm", clock="stopped")
    now = model.now()
    assert now["todaySeconds"] == 15 * 60 and now["since"] == 0


def test_without_the_clock_nothing_counted(model):
    now = model.now()
    assert now["todaySeconds"] == 0 and now["since"] == 0


def test_now_names_the_person_counted_and_their_picture(world, tmp_path):
    from apps.Time.model import TimeModel
    face = tmp_path / "face.png"
    face.write_bytes(b"png")
    model = TimeModel(active=world["active"], widget=world["widget"], today=lambda: TODAY, face=lambda: face)
    now = model.now()
    assert now["person"] == "Oliver" and now["picture"] == face.as_uri()
    model = TimeModel(active=world["active"], widget=world["widget"], today=lambda: TODAY, face=lambda: None)
    assert model.now()["picture"] == ""


def test_the_picture_from_the_system(tmp_path):
    from apps.Time.model import system_face
    home, accounts = tmp_path / "home", tmp_path / "accounts"
    home.mkdir()
    accounts.mkdir()
    assert system_face(home=home, login="oliver", accounts=accounts) is None
    (home / ".face").write_bytes(b"x")
    assert system_face(home=home, login="oliver", accounts=accounts) == home / ".face"
    (accounts / "oliver").write_bytes(b"x")  # the system's account settings come first
    assert system_face(home=home, login="oliver", accounts=accounts) == accounts / "oliver"


# --- the buffer, asked afterwards and gathered (Designdocument Time.md, 4.7) --------------------

@pytest.fixture
def buffered(world, tmp_path):
    from apps.Time.model import TimeModel
    from core import time_buffer as tb
    buffer, leisure = tb.places(tmp_path)  # in the root Projekte
    assert tb.ensure(buffer) and tb.ensure(leisure)
    tl.add(buffer, "Oliver", tl.Stretch(day=TODAY, start=time(14, 0), duration=timedelta(minutes=40),
                                        kind="auto", note="aktiv: Küche"), language="de")
    model = TimeModel(active=world["active"], widget=world["widget"], today=lambda: TODAY, home=tmp_path)
    return model, buffer, leisure


def test_the_buffer_lists_what_waits(buffered):
    model, _buffer, _leisure = buffered
    [row] = model.buffer()
    assert (row["day"], row["start"], row["minutes"], row["wasActive"]) == (TODAY.isoformat(), "14:00", 40, "Küche")


def test_buffered_time_may_go_to_the_projects_and_to_freizeit(buffered, world):
    model, buffer, leisure = buffered
    choices = model.buffer_choices()
    paths = [c["path"] for c in choices]
    assert paths[0] == str(leisure)  # Freizeit first: it is always there
    assert str(world["kueche"]) in paths and str(buffer) not in paths


def test_moving_out_of_the_buffer_corrects_it_there(buffered, world):
    model, _buffer, _leisure = buffered
    [row] = model.buffer()
    assert model.move_from_buffer(row, str(world["kueche"]))
    assert model.buffer() == []
    moved = tl.read(tl.time_file(world["kueche"], "Oliver")).stretches[-1]
    assert (moved.start, moved.duration, moved.kind) == (time(14, 0), timedelta(minutes=40), "corrected")


def test_without_a_buffer_there_is_nothing_to_ask(world, tmp_path):
    from apps.Time.model import TimeModel
    model = TimeModel(active=world["active"], widget=world["widget"], today=lambda: TODAY, home=tmp_path / "leer")
    assert model.buffer() == [] and not model.move_from_buffer({"day": TODAY.isoformat(), "minutes": 5}, str(world["kueche"]))


def test_now_says_how_sure_the_clock_is(model, world):
    world["widget"].mkdir(parents=True)
    (world["widget"] / "view.json").write_text(json.dumps(
        {"text": "Küche · 1:30", "state": "active", "items": [], "light": "red", "lightText": "Zeit geht\nin den Puffer"}))
    now = model.now()
    assert now["light"] == "red" and now["lightText"] == "Zeit geht\nin den Puffer"
    (world["widget"] / "view.json").write_text(json.dumps({"text": "Küche", "state": "active", "items": []}))
    assert model.now()["light"] == "grey"  # a clock of before says nothing: no colour


# --- the pictures of the overview (Designdocument Time.md, 5) ----------------------------------

def test_the_year_counts_the_project_with_its_children(model, world):
    days = model.year("")
    assert len(days) == 53 * 7
    today = next(d for d in days if d["day"] == TODAY.isoformat())
    assert today["minutes"] == 90 + 45  # Küche: Oliver and Liesl


def test_the_week_stacks_by_project_in_their_colours(model, world):
    from core import time_pictures as tp
    week = model.week(str(world["haus"]), TODAY.isoformat())
    day = next(d for d in week if d["day"] == TODAY.isoformat())
    assert {p["name"]: p["minutes"] for p in day["parts"]} == {"Küche": 135, "Haus": 30}
    assert all(p["color"] == tp.colour_of(Path(p["path"])) for p in day["parts"])
    assert week[0]["day"] == (TODAY - timedelta(days=TODAY.weekday())).isoformat()  # from Monday


def test_the_day_shows_the_buffer_too_ready_to_move(buffered, world):
    model, buffer, _leisure = buffered
    ribbon = model.day(str(world["kueche"]), TODAY.isoformat())
    paths = [s["path"] for s in ribbon["stretches"]]
    assert str(world["kueche"]) in paths and str(buffer) in paths  # the buffer lies outside Küche
    waiting = next(s for s in ribbon["stretches"] if s["path"] == str(buffer))
    assert waiting["buffer"] is True and waiting["row"]["start"] == "14:00"
    assert model.move_from_buffer(waiting["row"], str(world["kueche"]))
    assert not any(s.get("buffer") for s in model.day(str(world["kueche"]), TODAY.isoformat())["stretches"])


def test_several_rows_move_out_of_the_buffer_at_once(buffered, world):
    model, buffer, leisure = buffered
    tl.add(buffer, "Oliver", tl.Stretch(day=TODAY, start=time(16, 0), duration=timedelta(minutes=20),
                                        kind="auto", note=""), language="de", join=False)
    tl.add(buffer, "Oliver", tl.Stretch(day=TODAY, start=time(18, 0), duration=timedelta(minutes=10),
                                        kind="auto", note=""), language="de", join=False)
    rows = model.buffer()
    assert len(rows) == 3
    assert model.move_many_from_buffer(rows[:2], str(leisure)) == 2
    assert [r["start"] for r in model.buffer()] == ["18:00"]
    assert [s.start for s in tl.read(tl.time_file(leisure, "Oliver")).stretches] == [time(14, 0), time(16, 0)]
    assert model.move_many_from_buffer(rows[:2], str(leisure)) == 0  # gone already: nothing twice


def test_the_pictures_take_a_project_s_own_colour(model, world):
    (world["kueche"] / META_DIR / "Color.md").write_text("#ff8800\n")
    week = model.week(str(world["haus"]), TODAY.isoformat())
    parts = {p["name"]: p["color"] for d in week for p in d["parts"]}
    assert parts["Küche"] == "#ff8800"
    assert {p["name"]: p["color"] for p in model.overview(str(world["haus"]))["byProject"]}["Küche"] == "#ff8800"


# --- today's ribbon on Now (2026-12-13) ---------------------------------------------------------

def test_now_shows_today_over_all_projects_with_the_piece_under_way(buffered, world, tmp_path):
    from core import clock_widget as cw
    from apps.Time.model import TimeModel
    model, buffer, _leisure = buffered
    other = _project(tmp_path / "Woanders")  # not below the active project
    tl.add(other, "Oliver", tl.Stretch(day=TODAY, start=time(11, 0), duration=timedelta(minutes=20), kind="auto"),
           language="de")
    ledger = cw.Ledger(tmp_path / "ledger.json")
    ledger.seen(other, datetime(2026, 11, 17, 11, 20), "Oliver")
    world["widget"].mkdir(parents=True, exist_ok=True)
    since = datetime(2026, 11, 17, 15, 0).timestamp()
    (world["widget"] / "view.json").write_text(json.dumps(
        {"text": "Küche", "state": "active", "items": [], "booked": {"project": str(world["kueche"]), "since": since}}))
    model = TimeModel(active=world["active"], widget=world["widget"], today=lambda: TODAY, home=tmp_path,
                      ledger=tmp_path / "ledger.json", clock_now=lambda: since + 30 * 60)
    ribbon = model.today_ribbon()
    got = [(Path(s["path"]).name, s["start"], s["minutes"]) for s in ribbon["stretches"]]
    assert ("Küche", 9 * 60, 90) in got  # the active project's own row
    assert ("Woanders", 11 * 60, 20) in got  # worked on today, elsewhere
    assert ("Puffer", 14 * 60, 40) in got  # the buffer, ready to move
    assert ("Küche", 15 * 60, 30) in got  # under way, not written yet
    assert not any(Path(s["path"]).name == "Haus" for s in ribbon["stretches"])  # only one's own rows, own project
    assert [s for s in ribbon["stretches"] if s["start"] == 15 * 60][0]["running"] is True
