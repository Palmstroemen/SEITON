# clock_sources.py - what the clock is told by the system
#
# See "Designdocument Time.md", 4.1 to 4.3. Three things, and nothing more:
#   - the idle time: how long no input came. Asked from the desktop's idle monitor (Cinnamon,
#     GNOME), the freedesktop screensaver (KDE under X11) or, on X11, the XScreenSaver extension.
#     KDE under Wayland tells no idle time, only whether the screen is locked and since when.
#   - whether a program keeps the screensaver away (a video): the session manager's
#     "idle inhibited" flag (GNOME, Cinnamon), or KDE's power management.
#   - the active project: the top bar writes it into a small file, the clock reads it.
#   Under Wayland the idle time also comes from the Headline: the compositor tells it (and only
#   a Wayland client) "no input for a minute" and "input again" (ext-idle-notify,
#   core/wayland_idle.py); it writes that into a small file beside the active project.
#
# Security: the clock never reads which keys were pressed or where the mouse is; it asks only
# "how long since the last input?". D-Bus is asked through gdbus, one call each.

from __future__ import annotations

import configparser
import ctypes
import ctypes.util
import json
import os
import re
import subprocess
import time
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Callable, Iterable, List, Optional, Sequence, Tuple

from core.brand import CONFIG_DIR, config_dir

Run = Callable[[Sequence[str]], Tuple[int, str]]
_VALUE = re.compile(r"^\((?:(?:uint64|uint32|int64|int32)\s+)?(\d+|true|false),\)$")


def run_command(command: Sequence[str]) -> Tuple[int, str]:
    try:
        done = subprocess.run(list(command), capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""
    return done.returncode, done.stdout


def gdbus_value(output: str):
    """The one value of a gdbus answer: a number or true/false; None if it is something else."""
    match = _VALUE.match(output.strip())
    if not match:
        return None
    text = match.group(1)
    if text in ("true", "false"):
        return text == "true"
    return int(text)


def _call(run: Run, dest: str, path: str, method: str, *args: str):
    code, output = run(["gdbus", "call", "--session", "--dest", dest, "--object-path", path,
                        "--method", method, *args])
    return gdbus_value(output) if code == 0 else None


# --- idle time -------------------------------------------------------------------------------

@dataclass(frozen=True)
class BusIdle:
    """An idle monitor on the session bus; unit: seconds per answer unit (0.001: milliseconds)."""
    name: str
    dest: str
    path: str
    method: str
    unit: float

    def idle(self, run: Run) -> Optional[timedelta]:
        value = _call(run, self.dest, self.path, self.method)
        if value is None or isinstance(value, bool):
            return None
        return timedelta(seconds=value * self.unit)


class X11Idle:
    """The XScreenSaver extension of X11 (what xprintidle asks)."""
    name = "x11"

    class _Info(ctypes.Structure):
        _fields_ = [("window", ctypes.c_ulong), ("state", ctypes.c_int), ("kind", ctypes.c_int),
                    ("til_or_since", ctypes.c_ulong), ("idle", ctypes.c_ulong),
                    ("eventMask", ctypes.c_ulong)]

    def __init__(self, load: Callable[[str], Optional[ctypes.CDLL]] = None) -> None:
        self._load = load or _load_library
        self._libraries = None
        self._display = None

    def idle(self, _run: Run) -> Optional[timedelta]:
        if self._libraries is None:
            x11, xss = self._load("X11"), self._load("Xss")
            if x11 is None or xss is None:
                return None
            x11.XOpenDisplay.restype = ctypes.c_void_p
            x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
            x11.XDefaultRootWindow.restype = ctypes.c_ulong
            x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
            xss.XScreenSaverAllocInfo.restype = ctypes.POINTER(self._Info)
            xss.XScreenSaverQueryInfo.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(self._Info)]
            self._libraries = (x11, xss)
        x11, xss = self._libraries
        if self._display is None:
            self._display = x11.XOpenDisplay(None)
            if not self._display:
                self._display = None
                return None
        info = xss.XScreenSaverAllocInfo()
        try:
            if not xss.XScreenSaverQueryInfo(self._display, x11.XDefaultRootWindow(self._display), info):
                return None
            return timedelta(milliseconds=info.contents.idle)
        finally:
            x11.XFree(info)


def _load_library(name: str) -> Optional[ctypes.CDLL]:
    found = ctypes.util.find_library(name)
    if not found:
        return None
    try:
        return ctypes.CDLL(found)
    except OSError:
        return None


@dataclass(frozen=True)
class LockIdle:
    """KDE under Wayland: KWin answers GetSessionIdleTime with NotSupported and sets no IdleHint
    in logind; it only tells whether the screen is locked, and for how long (VM, Plasma 6.8.1,
    30 November 2026). The screen locks lock_after the last input, so locked the idle time is
    lock_after and the time locked; unlocked there was input within lock_after - shorter pauses
    are not seen. A lock by hand comes right after the input: lock_after 0."""
    lock_after: timedelta
    name: str = "kde-lock"

    def idle(self, run: Run) -> Optional[timedelta]:
        locked = _call(run, "org.freedesktop.ScreenSaver", "/ScreenSaver", "org.freedesktop.ScreenSaver.GetActive")
        if not isinstance(locked, bool):
            return None
        if not locked:
            return timedelta(0)
        since = _call(run, "org.freedesktop.ScreenSaver", "/ScreenSaver",
                      "org.freedesktop.ScreenSaver.GetActiveTime")
        if since is None or isinstance(since, bool):
            return self.lock_after
        return self.lock_after + timedelta(milliseconds=since)  # milliseconds, though it says seconds


KDE_LOCK_AFTER = timedelta(minutes=5)  # KDE's default for the automatic lock


def config_dirs() -> List[Path]:
    """Where desktop settings are looked for, the user's first (XDG base directories)."""
    home = os.environ.get("XDG_CONFIG_HOME", "").strip() or str(Path.home() / ".config")
    system = os.environ.get("XDG_CONFIG_DIRS", "").strip() or "/etc/xdg"
    return [Path(home)] + [Path(part) for part in system.split(":") if part]


def kde_lock_after(dirs: Optional[Iterable[Path]] = None) -> Optional[timedelta]:
    """When KDE locks the screen after the last input (kscreenlockerrc, [Daemon] Timeout in
    minutes); None when it does not lock by itself (Autolock=false). The user's file wins over
    the system's; what cannot be read is KDE's default."""
    found = {}
    for folder in (config_dirs() if dirs is None else dirs):
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        parser.optionxform = str
        try:
            parser.read_string((Path(folder) / "kscreenlockerrc").read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, configparser.Error):
            continue
        if parser.has_section("Daemon"):
            for key in ("Autolock", "Timeout"):
                if key not in found and parser.has_option("Daemon", key):
                    found[key] = parser.get("Daemon", key).strip()
    if found.get("Autolock", "true").lower() == "false":
        return None
    try:
        minutes = int(found.get("Timeout", ""))
    except ValueError:
        return KDE_LOCK_AFTER
    return timedelta(minutes=minutes) if minutes > 0 else KDE_LOCK_AFTER


MUFFIN = BusIdle("cinnamon", "org.cinnamon.Muffin.IdleMonitor", "/org/cinnamon/Muffin/IdleMonitor/Core",
                 "org.cinnamon.Muffin.IdleMonitor.GetIdletime", 0.001)
MUTTER = BusIdle("gnome", "org.gnome.Mutter.IdleMonitor", "/org/gnome/Mutter/IdleMonitor/Core",
                 "org.gnome.Mutter.IdleMonitor.GetIdletime", 0.001)
FREEDESKTOP = BusIdle("freedesktop", "org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver",
                      "org.freedesktop.ScreenSaver.GetSessionIdleTime", 1.0)
X11 = X11Idle()


class HeadlineIdle:
    """Under Wayland: since when no input came, as the Headline writes it (write_idle); a word
    older than STALE is not believed - the Headline writes every minute, one that is gone would
    else hold the clock in a pause or out of one. Asked anew even while a later source is kept
    (retry): it is only a file, and better than the screen lock."""
    name = "headline"
    retry = True
    STALE = 180.0  # seconds

    def __init__(self, place: Path, now: Callable[[], float] = time.time) -> None:
        self.place = Path(place)
        self.now = now

    def idle(self, _run: Run = None) -> Optional[timedelta]:
        try:
            data = json.loads(self.place.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict):
            return None
        since, written = data.get("since"), data.get("written")
        if not _number(written) or (since is not None and not _number(since)):
            return None
        now = self.now()
        if now - written > self.STALE:
            return None
        return timedelta(0) if since is None else timedelta(seconds=max(0.0, now - since))


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def idle_file() -> Path:
    """Where the Headline tells the clock since when no input came: beside the active project."""
    return active_file().with_name("idle.json")


def write_idle(place: Path, since: Optional[float], now: float) -> None:
    """since: when the last input was (seconds since the epoch), None while there is input."""
    place.parent.mkdir(parents=True, exist_ok=True)
    temporary = place.with_name(f".{place.name}.writing")
    temporary.write_text(json.dumps({"since": since, "written": now}), encoding="utf-8")
    os.replace(temporary, place)


def idle_sources(desktop: str = "", session: str = "", lock_after: timedelta = KDE_LOCK_AFTER,
                 headline: Optional[HeadlineIdle] = None) -> List:
    """The sources to try, the desktop's own first; under Wayland then the Headline; on KDE the
    screen lock last, after the idle time KDE still tells under X11."""
    desktop, session = desktop.lower(), session.lower()
    if "cinnamon" in desktop:
        order = [MUFFIN, FREEDESKTOP]
    elif "gnome" in desktop:
        order = [MUTTER, FREEDESKTOP]
    else:
        order = [FREEDESKTOP, MUFFIN, MUTTER]
    if session != "wayland":
        order.append(X11)
    elif headline is not None:
        order.append(headline)
    if "kde" in desktop:
        order.append(LockIdle(lock_after=lock_after))
    return order


class IdleTime:
    """The idle time from the first source that answers; that one is kept."""

    def __init__(self, sources: Optional[List] = None, run: Run = run_command,
                 lock_after: timedelta = KDE_LOCK_AFTER, headline: Optional[HeadlineIdle] = None) -> None:
        self.sources = sources if sources is not None else idle_sources(
            os.environ.get("XDG_CURRENT_DESKTOP", ""), os.environ.get("XDG_SESSION_TYPE", ""), lock_after,
            headline)
        self.run = run
        self.source = None

    def __call__(self) -> Optional[timedelta]:
        if self.source is not None:
            # A better source that may come back (the Headline) is asked first again.
            for source in self.sources[:self.sources.index(self.source)]:
                if getattr(source, "retry", False):
                    value = source.idle(self.run)
                    if value is not None:
                        self.source = source
                        return value
            value = self.source.idle(self.run)
            if value is not None:
                return value
            self.source = None
        for source in self.sources:
            value = source.idle(self.run)
            if value is not None:
                self.source = source
                return value
        return None


# --- the trace of work (4.6) -----------------------------------------------------------------

TRACE_HOLD = 300.0  # seconds a prompt holds its project


def trace_file() -> Path:
    """Where the Headline tells the clock in which project the person wrote last: beside the
    active project (inside the clock's sandbox the same read-only folder)."""
    return active_file().with_name("trace.json")


def write_trace(place: Path, project: Optional[Path], person: str, *, at: float, now: float) -> None:
    """project: the nearest project of the last prompt's folder (None: in no project); at: when
    the prompt was written; now: when this was written (the Headline writes it anew each beat)."""
    place.parent.mkdir(parents=True, exist_ok=True)
    temporary = place.with_name(f".{place.name}.writing")
    temporary.write_text(json.dumps({"project": str(project) if project else None, "person": person,
                                     "at": at, "written": now}, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, place)


class HeadlineTrace:
    """The fresh trace, as the Headline writes it (write_trace): (project, person), or None
    when the last prompt is older than the hold time, lay in no project, or the Headline is
    gone (a word older than STALE, as with the idle time)."""
    STALE = HeadlineIdle.STALE

    def __init__(self, place: Path, now: Callable[[], float] = time.time, hold: float = TRACE_HOLD) -> None:
        self.place = Path(place)
        self.now = now
        self.hold = hold
        self.at: Optional[float] = None  # when the fresh trace's prompt was written (4.8)

    def __call__(self) -> Optional[Tuple[Path, str]]:
        self.at = None
        try:
            data = json.loads(self.place.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict):
            return None
        project, person, at, written = (data.get("project"), data.get("person"), data.get("at"),
                                        data.get("written"))
        if not isinstance(project, str) or not project or not _number(at) or not _number(written):
            return None
        now = self.now()
        if now - written > self.STALE or now - at > self.hold:
            return None
        self.at = float(at)
        return Path(project), person if isinstance(person, str) else ""


# --- a video ---------------------------------------------------------------------------------

_IDLE_FLAG = "8"  # GsmInhibitorFlag "idle": a program keeps the session from going idle


class Inhibited:
    """Whether a program keeps the screensaver away (a video plays)."""

    def __init__(self, run: Run = run_command) -> None:
        self.run = run

    def __call__(self) -> bool:
        session = _call(self.run, "org.gnome.SessionManager", "/org/gnome/SessionManager",
                        "org.gnome.SessionManager.IsInhibited", _IDLE_FLAG)
        if session is True:
            return True
        power = _call(self.run, "org.freedesktop.PowerManagement", "/org/freedesktop/PowerManagement/Inhibit",
                      "org.freedesktop.PowerManagement.Inhibit.HasInhibit")
        return power is True


# --- the active project ----------------------------------------------------------------------

def active_file() -> Path:
    """Where the top bar tells the clock the active project: the runtime folder (gone at logout)."""
    runtime = os.environ.get("XDG_RUNTIME_DIR", "").strip()
    base = Path(runtime) / CONFIG_DIR if runtime else config_dir()
    return base / "active-project.json"


def write_active(place: Path, project: Optional[Path], person: str) -> None:
    place.parent.mkdir(parents=True, exist_ok=True)
    temporary = place.with_name(f".{place.name}.writing")
    temporary.write_text(json.dumps({"project": str(project) if project else None, "person": person},
                                    ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, place)


def read_active(place: Path) -> Tuple[Optional[Path], str]:
    try:
        data = json.loads(place.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, ""
    if not isinstance(data, dict):
        return None, ""
    project, person = data.get("project"), data.get("person")
    if not isinstance(project, str) or not project:
        return None, ""
    return Path(project), person if isinstance(person, str) else ""
