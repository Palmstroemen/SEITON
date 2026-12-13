"""The time screen's window, offscreen (apps/Time/main.qml): it starts without QML errors, shows
Now, and adding a row there writes it."""

import os
from datetime import date, time, timedelta
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Q_ARG, QCoreApplication, QEvent, QMetaObject, QtMsgType, qInstallMessageHandler  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

from core import clock_sources as cs  # noqa: E402
from core.brand import META_DIR, env_name  # noqa: E402


@pytest.fixture
def started(tmp_path, monkeypatch):
    from apps.Time.model import TimeModel
    from apps.Time.TimeScreen import load_time_screen

    monkeypatch.setenv(env_name("ACL_USER"), "Oliver")
    project = tmp_path / "Projekte" / "Küche"
    (project / META_DIR).mkdir(parents=True)
    (project / META_DIR / "Project.md").write_text("x")
    active = tmp_path / "run" / "seiton" / "active-project.json"
    cs.write_active(active, project, "Oliver")
    messages = []

    def handler(kind, _context, message):
        if kind in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg) and "file://" in message:
            messages.append(message)

    previous = qInstallMessageHandler(handler)
    app = QGuiApplication.instance() or QGuiApplication([])
    engine = load_time_screen(TimeModel(active=active, widget=tmp_path / "run" / "seiton-clock",
                                        today=lambda: date(2026, 11, 17), home=tmp_path), app)
    window = engine.rootObjects()[0]
    app.processEvents()
    yield {"engine": engine, "window": window, "app": app, "messages": messages, "project": project}
    window.close()
    engine.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()
    qInstallMessageHandler(previous)


def _named(started, name):
    from PySide6.QtCore import QObject
    return started["window"].findChildren(QObject, name)


def test_it_starts_without_qml_errors(started):
    assert not started["messages"], "\n".join(started["messages"])


def test_now_names_the_project_and_says_the_clock_is_not_running(started):
    assert _named(started, "nowProject")[0].property("text") == "Küche"
    assert _named(started, "clockNotRunning")[0].property("visible")


def test_adding_a_row_writes_it_and_lists_it(started):
    from core import time_log as tl
    backend = started["engine"]._backend
    assert backend.add({"day": "2026-11-17", "start": "", "minutes": backend.parseMinutes("1:30"),
                        "note": "Baumarkt"}, "")
    started["app"].processEvents()
    rows = tl.read(tl.time_file(started["project"], "Oliver")).stretches
    assert rows[0].note == "Baumarkt" and rows[0].duration == timedelta(minutes=90)
    assert started["window"].property("rows")[0]["note"] == "Baumarkt"


@pytest.mark.parametrize("text, minutes", [("1:30", 90), ("90", 90), ("0:05", 5), ("x", -1), ("1:75", -1)])
def test_a_duration_is_typed_as_hours_and_minutes_or_minutes(text, minutes):
    from apps.Time.TimeScreen import parse_minutes
    assert parse_minutes(text) == minutes


def test_started_as_a_script_it_finds_its_modules():
    # As a script its own folder comes first on sys.path (the Headline failed so, 2026-11-17).
    import subprocess
    import sys
    script = Path(__file__).resolve().parents[1] / "TimeScreen.py"
    probe = (f"import runpy, sys; sys.path.insert(0, {str(script.parent)!r}); "
             f"names = runpy.run_path({str(script)!r}, run_name='probe'); "
             "from apps.Time.model import TimeModel; assert names['TimeModel'] is TimeModel; print('ok')")
    done = subprocess.run([sys.executable, "-c", probe], cwd=str(script.parent), capture_output=True,
                          text=True, timeout=60, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip().endswith("ok")


def test_the_project_is_chosen_the_active_one_first(started):
    # Z7 (review 2026-11-18): Entries and Overview were about the active project only.
    [choice] = _named(started, "projectChoice")
    assert choice.property("currentText") == "Küche"


def test_a_beginning_can_be_given_when_adding(started):
    from PySide6.QtCore import QMetaObject
    from core import time_log as tl
    window = started["window"]
    for name, text in (("addStart", "9:30"), ("addDuration", "0:45"), ("addNote", "Holz")):
        _named(started, name)[0].setProperty("text", text)
    QMetaObject.invokeMethod(_named(started, "addButton")[0], "clicked")
    started["app"].processEvents()
    [row] = tl.read(tl.time_file(started["project"], "Oliver")).stretches
    assert row.start.strftime("%H:%M") == "09:30" and row.duration == timedelta(minutes=45)
    assert window.property("rows")[0]["note"] == "Holz"


def test_how_it_rounds_is_set_here(started):
    from core.settings import Settings
    mode, per = _named(started, "roundMode")[0], _named(started, "roundPer")[0]
    assert mode.property("currentValue") == "up" and per.property("currentValue") == "stretch"


def test_a_chosen_project_stays_chosen_when_the_screen_refreshes(started, tmp_path):
    window = started["window"]
    other = started["project"].parent / "Dachboden"
    (other / META_DIR).mkdir(parents=True)
    (other / META_DIR / "Project.md").write_text("x")
    window.setProperty("project", str(other))
    from PySide6.QtCore import QMetaObject
    QMetaObject.invokeMethod(window, "refresh")
    started["app"].processEvents()
    assert window.property("project") == str(other)


# --- the dial on Now (2026-11-18): a green wedge for the hour, a seconds hand while it counts --

def _view(started, **view):
    import json
    folder = started["project"].parents[1] / "run" / "seiton-clock"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "view.json").write_text(json.dumps(view))
    started["window"].setProperty("nowView", started["engine"].rootContext().contextProperty("timeScreen").now())
    started["app"].processEvents()


def test_the_dial_counts_on_while_the_clock_counts(started):
    import time as clock_time
    _view(started, text="Küche · 2:15", short="2:15", state="active", clock="runs",
          counter={"prefix": "Küche · ", "shortPrefix": "", "since": clock_time.time() - (2 * 3600 + 15 * 60 + 7)})
    [dial] = _named(started, "nowDial")
    assert dial.property("running") is True
    assert abs(dial.property("seconds") - (2 * 3600 + 15 * 60 + 7)) < 3
    # The wedge only shows that it runs (2026-11-18): opened, it begins at the top.
    assert dial.property("wedgeAngle") < 12


def test_standing_the_dial_stands(started):
    _view(started, text="Küche · 0:15 · gestoppt", short="0:15 · gestoppt", state="calm", clock="stopped")
    [dial] = _named(started, "nowDial")
    assert dial.property("running") is False and dial.property("seconds") == 15 * 60


def test_now_says_for_whom_it_counts(started):
    [person] = _named(started, "nowPerson")
    assert person.property("text") == "Oliver"


def test_stopped_is_said_in_the_dial_and_no_line_repeats_the_time(started):
    _view(started, text="Küche · 0:15 · gestoppt", short="0:15 · gestoppt", state="calm", clock="stopped")
    [stopped] = _named(started, "dialStopped")
    assert stopped.property("visible") and stopped.property("text") == "stopped"
    assert _named(started, "nowText") == []
    _view(started, text="Küche · 0:15", short="0:15", state="calm", clock="paused")
    assert not _named(started, "dialStopped")[0].property("visible")  # a pause is no stop



def test_standing_the_wedge_stays_where_it_was(started):
    import time as clock_time
    _view(started, text="Küche · 0:15", short="0:15", state="active", clock="runs",
          counter={"prefix": "", "shortPrefix": "", "since": clock_time.time() - (15 * 60 + 20)})
    [dial] = _named(started, "nowDial")
    _wait(started["app"], 600)  # it begins at the top and goes on
    running = dial.property("wedgeAngle")
    assert running > 0
    _view(started, text="Küche · 0:15 · gestoppt", short="0:15 · gestoppt", state="calm", clock="stopped")
    assert dial.property("running") is False and dial.property("wedgeAngle") == pytest.approx(running, abs=7)


def test_stop_and_start_sit_evenly_over_the_dial(started):
    from PySide6.QtQuick import QQuickItem
    window = started["window"]
    started["app"].processEvents()
    dial = window.findChild(QQuickItem, "nowDial")
    start = window.findChild(QQuickItem, "startButton")
    stop = window.findChild(QQuickItem, "stopButton")
    middle = dial.mapToScene(dial.boundingRect().center()).x()
    left = stop.mapToScene(stop.boundingRect().topLeft())  # Stop left, Start right
    right = start.mapToScene(start.boundingRect().topRight())
    assert abs((left.x() + right.x()) / 2 - middle) <= 2
    assert left.y() < dial.mapToScene(dial.boundingRect().topLeft()).y()  # above it (2026-11-19)
    assert start.width() == stop.width()



def _wait(app, ms):
    import time as clock_time
    end = clock_time.monotonic() + ms / 1000
    while clock_time.monotonic() < end:
        app.processEvents()
        clock_time.sleep(0.01)


def test_started_again_the_wedge_goes_on_where_it_stood(started):
    """It began anew at "57 seconds" (2026-11-18): the wedge is no measure, it goes on."""
    import time as clock_time
    app = started["app"]
    running = dict(text="Küche · 0:15", short="0:15", state="active", clock="runs")
    _view(started, **running, counter={"prefix": "", "shortPrefix": "", "since": clock_time.time() - 900})
    _wait(app, 1500)
    [dial] = _named(started, "nowDial")
    stood = dial.property("wedgeAngle")
    assert 3 < stood < 20  # about 1.5 s went by: 9 degrees
    _view(started, text="Küche · 0:15 · gestoppt", short="0:15 · gestoppt", state="calm", clock="stopped")
    stood = dial.property("wedgeAngle")
    _wait(app, 3000)  # long enough that running on through the stop would show (18 degrees)
    assert dial.property("wedgeAngle") == pytest.approx(stood, abs=0.5)
    # Started again: the clock's own seconds would put it at 57 s - it goes on from where it stood.
    _view(started, **running, counter={"prefix": "", "shortPrefix": "", "since": clock_time.time() - (15 * 60 + 57)})
    _wait(app, 300)
    assert dial.property("wedgeAngle") == pytest.approx(stood + 1.8, abs=3)  # 0.3 s on: 1.8 degrees


def test_a_click_on_start_runs_the_dial_at_once(started):
    """Up to six seconds went by before the dial moved (the screen read every 5 s)."""
    app = started["app"]
    _view(started, text="Küche · 0:15 · gestoppt", short="0:15 · gestoppt", state="calm", clock="stopped")
    [dial] = _named(started, "nowDial")
    assert dial.property("running") is False
    started["window"].setProperty("wish", "start")  # as the Start button does
    app.processEvents()
    assert dial.property("running") is True


def test_after_a_command_the_screen_reads_the_clock_soon(started):
    import time as clock_time
    app = started["app"]
    backend = started["engine"].rootContext().contextProperty("timeScreen")
    _view(started, text="Küche · 0:15 · gestoppt", short="0:15 · gestoppt", state="calm", clock="stopped")
    backend.start()
    folder = started["project"].parents[1] / "run" / "seiton-clock"
    import json
    (folder / "view.json").write_text(json.dumps(dict(
        text="Küche · 0:15", short="0:15", state="active", clock="runs",
        counter={"prefix": "", "shortPrefix": "", "since": clock_time.time() - 900})))  # the clock obeyed
    _wait(app, 900)
    now = started["window"].property("nowView")
    now = now.toVariant() if hasattr(now, "toVariant") else now
    assert now["clock"] == "runs"



def test_now_reads_person_then_stop_and_start_then_the_dial(started):
    """The order asked for (2026-11-19): who, the buttons (Stop left, Start right), the dial."""
    from PySide6.QtQuick import QQuickItem
    window = started["window"]
    started["app"].processEvents()

    def top(name):
        item = window.findChild(QQuickItem, name)
        return item.mapToScene(item.boundingRect().topLeft())
    assert top("nowPerson").y() < top("stopButton").y() < top("nowDial").y()
    assert top("stopButton").y() == top("startButton").y() and top("stopButton").x() < top("startButton").x()


def test_opened_standing_a_start_begins_at_the_top(started):
    """Opened while the clock stood, Start set the wedge to some angle (2026-11-19)."""
    import time as clock_time
    app = started["app"]
    _view(started, text="Küche · 0:15 · gestoppt", short="0:15 · gestoppt", state="calm", clock="stopped")
    _wait(app, 300)
    [dial] = _named(started, "nowDial")
    assert dial.property("wedgeAngle") == 0
    started["window"].setProperty("wish", "start")  # the click
    _wait(app, 300)
    assert dial.property("wedgeAngle") < 5
    _view(started, text="Küche · 0:15", short="0:15", state="active", clock="runs",
          counter={"prefix": "", "shortPrefix": "", "since": clock_time.time() - (15 * 60 + 57)})  # the clock obeyed
    _wait(app, 300)
    assert dial.property("wedgeAngle") < 8


def test_a_row_sets_the_beginning_by_the_day_and_the_duration_bold(started):
    """Without a heading one could take the beginning for an end (2026-11-19): it stands by
    the day, the duration apart and bold - that is what it is about."""
    from PySide6.QtQuick import QQuickItem
    backend = started["engine"]._backend
    assert backend.add({"day": "2026-11-17", "start": "09:30", "minutes": 90, "note": "Baumarkt"}, "")
    window = started["window"]
    from PySide6.QtCore import QMetaObject
    QMetaObject.invokeMethod(window.findChild(QQuickItem, "tabEntries"), "click")  # its list makes rows when shown
    _wait(started["app"], 300)

    def found(item, name):  # a list's rows are no QObject children: through the visual items
        for child in item.childItems():
            if child.objectName() == name:
                return child
            deeper = found(child, name)
            if deeper is not None:
                return deeper
        return None
    day, begin, duration = (found(window.contentItem(), name) for name in ("entryDay", "entryStart", "entryDuration"))

    def left(item):
        return item.mapToScene(item.boundingRect().topLeft()).x()

    def right(item):
        return item.mapToScene(item.boundingRect().topRight()).x()
    assert left(begin) - right(day) < left(duration) - right(begin)
    assert duration.property("font").bold() and not begin.property("font").bold()
    assert duration.property("text") == "1:30" and begin.property("text") == "09:30"


def test_its_title_says_time_tracking(started):
    # 2026-11-19: "Zeit" alone said little in the title bar and the taskbar.
    assert started["window"].property("title") == "Time tracking"


def test_in_german_it_is_zeiterfassung():
    import xml.etree.ElementTree as ET
    from pathlib import Path
    ts = Path(__file__).resolve().parents[1] / "i18n" / "time_de.ts"
    found = {m.findtext("source"): m.findtext("translation") for m in ET.parse(ts).iter("message")}
    assert found["Time tracking"] == "Zeiterfassung"


def test_the_buffer_tab_moves_what_waits(started, tmp_path):
    """Design 4.7: asked afterwards and gathered; the project that was active comes first."""
    from core import time_buffer as tb
    from core import time_log as tl
    buffer, leisure = tb.places(tmp_path)
    assert tb.ensure(buffer) and tb.ensure(leisure)
    tl.add(buffer, "Oliver", tl.Stretch(day=date(2026, 11, 17), start=None, duration=timedelta(minutes=25),
                                        kind="auto", note="aktiv: Küche"), language="de")
    backend = started["engine"]._backend
    window = started["window"]
    window.setProperty("bufferChoices", backend.bufferChoices())
    backend.changed.emit()
    started["app"].processEvents()
    assert _named(started, "tabBuffer")[0].property("text").endswith("(1)")
    [row] = window.property("bufferRows")
    assert backend.moveFromBuffer(row, str(started["project"]))
    started["app"].processEvents()
    assert window.property("bufferRows") == []
    assert tl.read(tl.time_file(started["project"], "Oliver")).stretches[-1].kind == "corrected"


def test_the_dial_takes_the_colour_of_the_light(started):
    """Design 4.8: green, orange, red while it counts; grey when it stands."""
    [dial] = _named(started, "nowDial")
    dial.setProperty("running", True)
    for light, colour in (("green", "#b2e3bb"), ("orange", "#ebd19c"), ("red", "#e2402b")):  # the logo's
        dial.setProperty("light", light)
        assert dial.property("wedgeColor").name() == colour
    dial.setProperty("lightText", "Zeit geht\nin den Puffer")
    started["app"].processEvents()
    assert _named(started, "dialLight")[0].property("visible")
    dial.setProperty("running", False)
    assert dial.property("wedgeColor").name() not in ("#b2e3bb", "#ebd19c", "#e2402b")


def test_the_overview_draws_a_year_a_week_and_a_day(started):
    """Design 5: squares, bars, a ribbon - each picture gets its numbers, without QML errors."""
    from PySide6.QtCore import QMetaObject
    from core import time_log as tl
    tl.add(started["project"], "Oliver", tl.Stretch(day=date(2026, 11, 17), start=time(9, 0),
                                                    duration=timedelta(minutes=90), kind="auto"), language="de")
    [pictures] = _named(started, "pictures")
    QMetaObject.invokeMethod(pictures, "refresh")  # the file was written after the screen came up
    started["app"].processEvents()
    week = pictures.property("weekDays")
    assert len(week) == 7 and week[1]["parts"][0]["minutes"] == 90  # the 17th is a Tuesday
    pictures.setProperty("mode", "year")
    started["app"].processEvents()
    assert len(pictures.property("yearDays")) == 53 * 7
    pictures.setProperty("day", "2026-11-17")
    pictures.setProperty("mode", "day")
    started["app"].processEvents()
    [stretch] = pictures.property("ribbon")["stretches"]
    assert stretch["start"] == 9 * 60 and stretch["minutes"] == 90
    assert not started["messages"], "\n".join(started["messages"])


def test_several_buffer_rows_move_at_once(started, tmp_path):
    """Ticked, one target, one click (2026-12-13)."""
    from core import time_buffer as tb
    from core import time_log as tl
    buffer, leisure = tb.places(tmp_path)
    assert tb.ensure(buffer) and tb.ensure(leisure)
    for hour in (9, 11, 15):
        tl.add(buffer, "Oliver", tl.Stretch(day=date(2026, 11, 17), start=time(hour, 0), duration=timedelta(minutes=25),
                                            kind="auto", note=""), language="de", join=False)
    backend = started["engine"]._backend
    window = started["window"]
    backend.changed.emit()
    started["app"].processEvents()
    rows = window.property("bufferRows")
    assert len(rows) == 3
    for row in rows[:2]:
        QMetaObject.invokeMethod(window, "tick", Q_ARG("QVariant", row), Q_ARG("QVariant", True))
    started["app"].processEvents()
    [button] = _named(started, "bufferMoveTicked")
    assert button.property("count") == 2
    assert backend.moveManyFromBuffer(rows[:2], str(leisure)) == 2
    started["app"].processEvents()
    assert [r["start"] for r in window.property("bufferRows")] == ["15:00"]


def test_now_shows_today_as_a_ribbon_under_the_dial(started):
    from core import time_log as tl
    tl.add(started["project"], "Oliver", tl.Stretch(day=date(2026, 11, 17), start=time(9, 0),
                                                    duration=timedelta(minutes=45), kind="auto"), language="de")
    started["engine"]._backend.changed.emit()
    started["app"].processEvents()
    [ribbon] = _named(started, "nowRibbon")
    assert [(s["name"], s["minutes"]) for s in ribbon.property("ribbon")["stretches"]] == [("Küche", 45)]
    assert not started["messages"], "\n".join(started["messages"])
