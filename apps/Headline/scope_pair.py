"""Two Scopes side by side (apps/Scope/Designdocument Headline.md, "Open in Scope").

"Open in Scope" while one runs: a second one starts, and the two share the screen, so files can
be dragged from one to the other. While two (or more) run, none starts: the two used last come to
the front, side by side. Two that already stand clear of each other keep their place and size:
whoever set them 60 to 40, or one on each screen, finds them so.

A program can move another's window only on X11 (EWMH messages to the window manager). Elsewhere
(Wayland, offscreen) there is no ScopePair, and "Open in Scope" just starts one more.
"""

from __future__ import annotations

from typing import Callable, List, Optional, Tuple

from core.brand import NAME

Rect = Tuple[int, int, int, int]  # x, y, width, height in device pixels

TITLE = f"Scope - {NAME}"  # apps/Scope/main.qml; the same however Scope was started
LOOK_MS = 150  # how often to look for the new window
GIVE_UP_MS = 20000  # it did not come up: the one there stays as it is
SETTLE_MS = 200  # the window manager's time to take a window out of "maximised"


def halves(room: Rect) -> Tuple[Rect, Rect]:
    x, y, width, height = room
    left = width // 2
    return (x, y, left, height), (x + left, y, width - left, height)


def overlap(a: Rect, b: Rect) -> bool:
    return (a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3])


def device_room(screen: Rect, available: Rect, ratio: float) -> Rect:
    """The free room of a screen in device pixels, from Qt's: a screen's origin is in device
    pixels already, everything within it in logical ones."""
    return (screen[0] + round((available[0] - screen[0]) * ratio),
            screen[1] + round((available[1] - screen[1]) * ratio),
            round(available[2] * ratio), round(available[3] * ratio))


class X11Windows:
    """The windows through the window manager (EWMH)."""

    def __init__(self, display) -> None:
        self._display = display
        self._root = display.screen().root

    @classmethod
    def connect(cls) -> Optional["X11Windows"]:
        try:
            from Xlib import display
            connection = display.Display()
        except Exception:  # no Xlib, no X server
            return None
        # A window may close between two requests: such an error is no reason to print or to end.
        connection.set_error_handler(lambda *_: None)
        return cls(connection)

    def _property(self, window, name: str) -> list:
        from Xlib import X
        found = window.get_full_property(self._display.intern_atom(name), X.AnyPropertyType)
        return found.value if found is not None else []

    def _window(self, wid: int):
        return self._display.create_resource_object("window", wid)

    def scopes(self) -> List[int]:
        """Scope's windows, the one used last at the end."""
        found = []
        for wid in self._property(self._root, "_NET_CLIENT_LIST_STACKING"):
            try:
                name = bytes(self._property(self._window(wid), "_NET_WM_NAME")).decode("utf-8", "replace")
            except Exception:  # closed meanwhile
                continue
            if name == TITLE:
                found.append(int(wid))
        return found

    def _extents(self, wid: int) -> Tuple[int, int, int, int]:
        found = list(self._property(self._window(wid), "_NET_FRAME_EXTENTS"))
        return tuple(found[:4]) if len(found) >= 4 else (0, 0, 0, 0)  # left, right, top, bottom

    def rect(self, wid: int) -> Optional[Rect]:
        """The window with its frame, or None when it is gone."""
        try:
            window = self._window(wid)
            size = window.get_geometry()
            at = self._root.translate_coords(window, 0, 0)
            left, right, top, bottom = self._extents(wid)
        except Exception:
            return None
        return (at.x - left, at.y - top, size.width + left + right, size.height + top + bottom)

    def _ask(self, wid: int, name: str, *data: int) -> None:
        from Xlib import X
        from Xlib.protocol import event
        message = event.ClientMessage(window=self._window(wid), client_type=self._display.intern_atom(name),
                                      data=(32, (list(data) + [0] * 5)[:5]))
        self._root.send_event(message, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)

    def free(self, wid: int) -> None:
        """Out of maximised and full screen: only then it can be placed."""
        atom = self._display.intern_atom
        self._ask(wid, "_NET_WM_STATE", 0, atom("_NET_WM_STATE_MAXIMIZED_VERT"),
                  atom("_NET_WM_STATE_MAXIMIZED_HORZ"), 2)
        self._ask(wid, "_NET_WM_STATE", 0, atom("_NET_WM_STATE_FULLSCREEN"), 0, 2)
        self._display.flush()

    def place(self, wid: int, rect: Rect) -> None:
        """The window, its frame included, on rect."""
        left, right, top, bottom = self._extents(wid)
        x, y, width, height = rect
        static, x_y_w_h, pager = 10, 0b1111 << 8, 2 << 12  # x, y are the inside's corner
        self._ask(wid, "_NET_MOVERESIZE_WINDOW", static | x_y_w_h | pager, x + left, y + top,
                  width - left - right, height - top - bottom)
        self._display.flush()

    def front(self, wid: int) -> None:
        """On this workspace, out of the taskbar, above the others, active."""
        from Xlib import X
        here = list(self._property(self._root, "_NET_CURRENT_DESKTOP"))
        if here:
            self._ask(wid, "_NET_WM_DESKTOP", int(here[0]), 2)
        self._ask(wid, "_NET_ACTIVE_WINDOW", 2, X.CurrentTime, 0)
        self._display.flush()


class ScopePair:
    """What "Open in Scope" does. windows: X11Windows; room() -> the free room of the screen the
    person is at; later(ms, call): a timer (tests run it by hand)."""

    def __init__(self, windows, room: Callable[[], Rect], later: Callable[[int, Callable], None]) -> None:
        self._windows, self._room, self._later = windows, room, later
        self._waiting = False

    def open(self, start: Callable[[], None]) -> None:
        """start() begins a Scope (it may raise OSError)."""
        if self._waiting:
            return  # the second is on its way: a further click brings no third
        there = self._windows.scopes()
        if len(there) >= 2:
            self._show(there[-2:])
            return
        start()
        if there:
            self._waiting = True
            self._look(there[0], GIVE_UP_MS)

    def _look(self, first: int, left_ms: int) -> None:
        there = self._windows.scopes()
        new = [wid for wid in there if wid != first]
        if new and first in there:
            self._waiting = False
            self._side_by_side([first, new[-1]])
        elif new or left_ms <= 0:
            self._waiting = False  # the first was closed meanwhile, or no second came
        else:
            self._later(LOOK_MS, lambda: self._look(first, left_ms - LOOK_MS))

    def _show(self, pair: List[int]) -> None:
        rects = {wid: self._windows.rect(wid) for wid in pair}
        if None in rects.values():
            return
        pair = sorted(pair, key=lambda wid: rects[wid][0])  # each keeps its side
        if overlap(rects[pair[0]], rects[pair[1]]):
            self._side_by_side(pair)
        else:
            self._front(pair)

    def _side_by_side(self, pair: List[int]) -> None:
        room = self._room()
        self._front(pair)  # first: a window in the taskbar is not placed
        for wid in pair:
            self._windows.free(wid)

        def place():
            for wid, rect in zip(pair, halves(room)):
                self._windows.place(wid, rect)
        self._later(SETTLE_MS, place)

    def _front(self, pair: List[int]) -> None:
        for wid in pair:
            self._windows.front(wid)


def on_this_desktop() -> Optional[ScopePair]:
    """The pair where windows can be placed: Qt on X11. Else None."""
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QCursor, QGuiApplication

    if QGuiApplication.platformName() != "xcb":
        return None  # Wayland; and never the person's windows from an offscreen test
    windows = X11Windows.connect()
    if windows is None:
        return None

    def room() -> Rect:
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        return device_room(screen.geometry().getRect(), screen.availableGeometry().getRect(),
                           screen.devicePixelRatio())
    return ScopePair(windows, room, QTimer.singleShot)
