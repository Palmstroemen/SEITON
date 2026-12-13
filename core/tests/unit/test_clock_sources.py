"""What the clock is told by the system (core/clock_sources.py, "Designdocument Time.md" 4.2,
4.3): the idle time (how long no input came, never which input), whether a program keeps the
screensaver away (a video), and the active project, which the top bar writes into a small file.
The commands are recorded, not run: the tests do not touch the desktop."""

from datetime import timedelta
from pathlib import Path

import pytest

from core import clock_sources as cs


class Bus:
    """Answers gdbus calls from a table: (dest, method) -> output, or missing (an error)."""

    def __init__(self, answers):
        self.answers = answers
        self.calls = []

    def __call__(self, command):
        self.calls.append(command)
        dest = command[command.index("--dest") + 1]
        method = command[command.index("--method") + 1]
        answer = self.answers.get((dest, method))
        if answer is None:
            return 1, ""
        return 0, answer


# --- reading gdbus ---------------------------------------------------------------------------

@pytest.mark.parametrize("output, value", [
    ("(uint64 19195,)\n", 19195), ("(uint32 5,)", 5), ("(false,)", False), ("(true,)", True),
])
def test_gdbus_answers_are_read(output, value):
    assert cs.gdbus_value(output) == value


def test_an_answer_one_cannot_read_is_none():
    assert cs.gdbus_value("Error: org.freedesktop.DBus.Error.ServiceUnknown") is None


# --- idle time -------------------------------------------------------------------------------

def test_cinnamons_idle_monitor_counts_milliseconds():
    bus = Bus({("org.cinnamon.Muffin.IdleMonitor", "org.cinnamon.Muffin.IdleMonitor.GetIdletime"): "(uint64 19195,)"})
    assert cs.MUFFIN.idle(bus) == timedelta(milliseconds=19195)


def test_the_freedesktop_screensaver_counts_seconds():
    bus = Bus({("org.freedesktop.ScreenSaver", "org.freedesktop.ScreenSaver.GetSessionIdleTime"): "(uint32 42,)"})
    assert cs.FREEDESKTOP.idle(bus) == timedelta(seconds=42)


def test_a_service_that_is_not_there_gives_no_idle_time():
    assert cs.MUTTER.idle(Bus({})) is None


def test_the_first_source_that_answers_is_kept():
    bus = Bus({("org.freedesktop.ScreenSaver", "org.freedesktop.ScreenSaver.GetSessionIdleTime"): "(uint32 3,)"})
    idle = cs.IdleTime([cs.MUTTER, cs.MUFFIN, cs.FREEDESKTOP], run=bus)
    assert idle() == timedelta(seconds=3)
    bus.calls.clear()
    assert idle() == timedelta(seconds=3)
    assert len(bus.calls) == 1  # no more asking the others


def test_when_no_source_answers_the_idle_time_is_unknown():
    assert cs.IdleTime([cs.MUTTER, cs.MUFFIN], run=Bus({}))() is None


def test_the_order_follows_the_desktop():
    assert cs.idle_sources("X-Cinnamon", "x11")[0] is cs.MUFFIN
    assert cs.idle_sources("GNOME", "wayland")[0] is cs.MUTTER
    assert cs.idle_sources("KDE", "wayland")[0] is cs.FREEDESKTOP
    assert cs.X11 in cs.idle_sources("XFCE", "x11")
    assert cs.X11 not in cs.idle_sources("GNOME", "wayland")


def test_x11_without_its_library_gives_no_idle_time():
    assert cs.X11Idle(load=lambda name: None).idle(None) is None


# --- KDE under Wayland: only the screen lock (VM, Plasma 6.8.1, 30 November 2026) -------------

LOCKED = ("org.freedesktop.ScreenSaver", "org.freedesktop.ScreenSaver.GetActive")
LOCKED_FOR = ("org.freedesktop.ScreenSaver", "org.freedesktop.ScreenSaver.GetActiveTime")


def test_kwin_under_wayland_gives_no_idle_time_only_the_lock():
    """GetSessionIdleTime answers NotSupported there: the clock goes on to the lock."""
    bus = Bus({LOCKED: "(true,)", LOCKED_FOR: "(uint32 60000,)"})
    idle = cs.IdleTime(cs.idle_sources("KDE", "wayland", lock_after=timedelta(minutes=5)), run=bus)
    assert idle() == timedelta(minutes=6)


def test_locked_the_idle_time_began_the_lock_time_before_the_lock():
    """KDE counts how long it is locked in milliseconds, though the method says seconds."""
    lock = cs.LockIdle(lock_after=timedelta(minutes=5))
    assert lock.idle(Bus({LOCKED: "(true,)", LOCKED_FOR: "(uint32 779743,)"})) == \
        timedelta(minutes=5, milliseconds=779743)


def test_unlocked_there_was_input_within_the_lock_time():
    lock = cs.LockIdle(lock_after=timedelta(minutes=5))
    assert lock.idle(Bus({LOCKED: "(false,)"})) == timedelta(0)


def test_locked_without_its_duration_the_lock_time_at_least():
    lock = cs.LockIdle(lock_after=timedelta(minutes=5))
    assert lock.idle(Bus({LOCKED: "(true,)"})) == timedelta(minutes=5)


def test_without_the_screensaver_the_lock_gives_nothing():
    assert cs.LockIdle(lock_after=timedelta(minutes=5)).idle(Bus({})) is None


def test_the_lock_comes_after_the_real_idle_time():
    """KDE under X11 still answers GetSessionIdleTime: that one, to the second, is kept."""
    for session in ("wayland", "x11"):
        order = cs.idle_sources("KDE", session)
        assert order.index(cs.FREEDESKTOP) < [type(s) for s in order].index(cs.LockIdle)
    assert not any(isinstance(s, cs.LockIdle) for s in cs.idle_sources("GNOME", "wayland"))


def test_the_lock_time_from_kdes_settings(tmp_path):
    user, system = tmp_path / "user", tmp_path / "xdg"
    user.mkdir(), system.mkdir()
    assert cs.kde_lock_after([user, system]) == timedelta(minutes=5)  # KDE's default
    (system / "kscreenlockerrc").write_text("[Daemon]\nTimeout=10\n")
    assert cs.kde_lock_after([user, system]) == timedelta(minutes=10)
    (user / "kscreenlockerrc").write_text("[Daemon]\nTimeout=3\n")
    assert cs.kde_lock_after([user, system]) == timedelta(minutes=3)  # the user's wins


def test_without_the_automatic_lock_only_a_lock_by_hand_is_a_pause(tmp_path):
    """Autolock off: the screen is locked by hand, right after the last input."""
    (tmp_path / "kscreenlockerrc").write_text("[Daemon]\nAutolock=false\nTimeout=10\n")
    assert cs.kde_lock_after([tmp_path]) is None


# --- Wayland: the Headline tells the idle time (ext-idle-notify, core/wayland_idle.py) --------

def test_the_headline_tells_since_when_no_input_came(tmp_path):
    place = tmp_path / "idle.json"
    cs.write_idle(place, since=1000.0, now=1060.0)
    assert cs.HeadlineIdle(place, now=lambda: 1120.0).idle(None) == timedelta(seconds=120)


def test_with_input_the_headline_says_there_is_no_idle_time(tmp_path):
    place = tmp_path / "idle.json"
    cs.write_idle(place, since=None, now=1000.0)
    assert cs.HeadlineIdle(place, now=lambda: 1030.0).idle(None) == timedelta(0)


@pytest.mark.parametrize("text", [None, "", "not json", "[]", '{"since": "soon", "written": 1000}'])
def test_without_a_readable_word_from_the_headline_nothing(tmp_path, text):
    place = tmp_path / "idle.json"
    if text is not None:
        place.write_text(text)
    assert cs.HeadlineIdle(place, now=lambda: 1000.0).idle(None) is None


def test_a_headline_that_stopped_telling_is_not_believed(tmp_path):
    """It writes every minute; a crashed one would else keep the clock in a pause, or out of one."""
    place = tmp_path / "idle.json"
    cs.write_idle(place, since=None, now=1000.0)
    assert cs.HeadlineIdle(place, now=lambda: 1000.0 + 179).idle(None) == timedelta(0)
    assert cs.HeadlineIdle(place, now=lambda: 1000.0 + 181).idle(None) is None


def test_the_idle_file_lies_beside_the_active_project(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    assert cs.idle_file().parent == cs.active_file().parent


def test_under_wayland_the_headline_comes_after_the_desktops_own_monitor(tmp_path):
    headline = cs.HeadlineIdle(tmp_path / "idle.json")
    kde = cs.idle_sources("KDE", "wayland", headline=headline)
    assert kde.index(cs.FREEDESKTOP) < kde.index(headline) < [type(s) for s in kde].index(cs.LockIdle)
    gnome = cs.idle_sources("GNOME", "wayland", headline=headline)
    assert gnome.index(cs.MUTTER) < gnome.index(headline)
    assert headline not in cs.idle_sources("X-Cinnamon", "x11", headline=headline)  # X11 tells it itself


def test_a_headline_that_comes_back_is_preferred_again(tmp_path):
    """The lock always answers on KDE: once kept, the Headline would never be asked again."""
    place = tmp_path / "idle.json"
    clock = {"now": 1000.0}
    headline = cs.HeadlineIdle(place, now=lambda: clock["now"])
    bus = Bus({LOCKED: "(false,)"})
    idle = cs.IdleTime([headline, cs.LockIdle(lock_after=timedelta(minutes=5))], run=bus)
    assert idle() == timedelta(0) and isinstance(idle.source, cs.LockIdle)
    cs.write_idle(place, since=900.0, now=1000.0)
    assert idle() == timedelta(seconds=100) and idle.source is headline


@pytest.mark.parametrize("text", ["[Daemon]\nTimeout=soon\n", "no ini at all", "[Daemon]\nTimeout=-4\n"])
def test_a_broken_lock_setting_is_kdes_default(tmp_path, text):
    (tmp_path / "kscreenlockerrc").write_text(text)
    assert cs.kde_lock_after([tmp_path]) == timedelta(minutes=5)


# --- a video ---------------------------------------------------------------------------------

def test_the_session_manager_says_whether_idle_is_inhibited():
    method = ("org.gnome.SessionManager", "org.gnome.SessionManager.IsInhibited")
    assert cs.Inhibited(run=Bus({method: "(true,)"}))() is True
    bus = Bus({method: "(false,)"})
    assert cs.Inhibited(run=bus)() is False
    assert bus.calls[0][-1] == "8"  # the flag "idle"


def test_kde_tells_it_by_power_management():
    method = ("org.freedesktop.PowerManagement", "org.freedesktop.PowerManagement.Inhibit.HasInhibit")
    assert cs.Inhibited(run=Bus({method: "(true,)"}))() is True


def test_without_any_answer_nothing_is_inhibited():
    assert cs.Inhibited(run=Bus({}))() is False


# --- the active project ----------------------------------------------------------------------

def test_the_top_bar_writes_the_active_project_and_the_clock_reads_it(tmp_path):
    place = tmp_path / "active-project.json"
    cs.write_active(place, Path("/p/Küche"), "Oliver")
    assert cs.read_active(place) == (Path("/p/Küche"), "Oliver")
    cs.write_active(place, None, "")
    assert cs.read_active(place) == (None, "")


@pytest.mark.parametrize("text", [None, "", "{", '{"project": 3}', '["x"]'])
def test_no_or_a_broken_file_is_no_project(tmp_path, text):
    place = tmp_path / "active-project.json"
    if text is not None:
        place.write_text(text)
    assert cs.read_active(place) == (None, "")


def test_the_file_lies_in_the_runtime_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    assert cs.active_file() == tmp_path / "seiton" / "active-project.json"


# --- the trace of work (4.6): the Headline tells the clock where the person last wrote ---------

def test_a_fresh_trace_is_read(tmp_path):
    place = tmp_path / "trace.json"
    cs.write_trace(place, Path("/p/SEITON"), "oliver", at=1000.0, now=1010.0)
    trace = cs.HeadlineTrace(place, now=lambda: 1150.0)
    assert trace() == (Path("/p/SEITON"), "oliver")


def test_a_trace_older_than_the_hold_time_is_none(tmp_path):
    place = tmp_path / "trace.json"
    cs.write_trace(place, Path("/p/SEITON"), "oliver", at=1000.0, now=1300.0)
    assert cs.HeadlineTrace(place, now=lambda: 1000.0 + 5 * 60 + 1)() is None


def test_a_headline_gone_is_not_believed(tmp_path):
    place = tmp_path / "trace.json"
    cs.write_trace(place, Path("/p/SEITON"), "oliver", at=1000.0, now=1000.0)
    assert cs.HeadlineTrace(place, now=lambda: 1000.0 + cs.HeadlineTrace.STALE + 1)() is None


def test_a_prompt_in_no_project_is_no_trace_and_broken_files_are_none(tmp_path):
    place = tmp_path / "trace.json"
    cs.write_trace(place, None, "", at=1000.0, now=1000.0)
    assert cs.HeadlineTrace(place, now=lambda: 1010.0)() is None
    place.write_text('{"project": 3, "at": "x"}', encoding="utf-8")
    assert cs.HeadlineTrace(place, now=lambda: 1010.0)() is None
    assert cs.HeadlineTrace(tmp_path / "none.json")() is None
    assert cs.trace_file().name == "trace.json" and cs.trace_file().parent == cs.active_file().parent
