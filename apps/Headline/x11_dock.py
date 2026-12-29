"""The line at the top edge on X11 (apps/Scope/Designdocument Headline.md, 3).

The window says it is a dock (`_NET_WM_WINDOW_TYPE_DOCK`): no frame, on every workspace, above
the others, as a panel. While it is always there it keeps its room with a strut
(`_NET_WM_STRUT_PARTIAL`, and `_NET_WM_STRUT` for older window managers): maximised windows stop
below it. While it hides itself it keeps none. Wayland has no such properties; there the
Headline runs on XWayland (`xcb_under_wayland`) until it has a layer-shell surface.
"""

from __future__ import annotations

from typing import List, Mapping, Optional, Tuple

Rect = Tuple[int, int, int, int]


def xcb_under_wayland(env: Mapping[str, str]) -> bool:
    """Whether the Headline should ask Qt for XWayland (QT_QPA_PLATFORM=xcb): in a Wayland session
    with an X display beside it, when nobody chose a platform. Native on Wayland it is a plain
    window, shown as a thin line in the middle and in the window list (KWin, Cinnamon 6.8, 2026-12);
    the layer-shell it would need, LayerShellQt, is built against the system's Qt and refused by
    the Qt of PySide6. Its idle notice keeps its own Wayland connection (core/wayland_idle.py)."""
    if env.get("QT_QPA_PLATFORM"):
        return False
    wayland = env.get("XDG_SESSION_TYPE") == "wayland" or bool(env.get("WAYLAND_DISPLAY"))
    return wayland and bool(env.get("DISPLAY"))


def strut(screen: Rect, height: int) -> List[int]:
    """_NET_WM_STRUT_PARTIAL for a line of `height` at the top of `screen` (x, y, w, h in root
    coordinates): left, right, top, bottom, then the start and end of each side's range."""
    x, y, width, _h = screen
    return [0, 0, y + height, 0, 0, 0, 0, 0, x, x + width - 1, 0, 0]


def device_strut(screen: Rect, height: int, ratio: float) -> List[int]:
    """strut() from what Qt gives: the screen's origin in device pixels, its size and the
    line's height in logical ones, scaled by the device pixel ratio (HiDPI, Cinnamon's text
    scaling); X11 counts device pixels (review 2026-11-18, H4)."""
    x, y, width, high = screen
    return strut((x, y, round(width * ratio), round(high * ratio)), round(height * ratio))


def apply(display, window_id: int, partial: Optional[List[int]]) -> None:
    """Make window_id a dock; with `partial` keeping that room, without it keeping none.
    display: an Xlib display (or anything with intern_atom, create_resource_object, flush)."""
    window = display.create_resource_object("window", window_id)
    atom = display.intern_atom
    window.change_property(atom("_NET_WM_WINDOW_TYPE"), atom("ATOM"), 32,
                           [atom("_NET_WM_WINDOW_TYPE_DOCK")])
    if partial is None:
        window.delete_property(atom("_NET_WM_STRUT_PARTIAL"))
        window.delete_property(atom("_NET_WM_STRUT"))
    else:
        window.change_property(atom("_NET_WM_STRUT_PARTIAL"), atom("CARDINAL"), 32, partial)
        window.change_property(atom("_NET_WM_STRUT"), atom("CARDINAL"), 32, partial[:4])
    display.flush()


def apply_to(window_id: int, partial: Optional[List[int]]) -> bool:
    """apply() on the running X server; False where there is none (Wayland, offscreen)."""
    try:
        from Xlib import display as xdisplay
    except Exception:
        return False
    try:
        connection = xdisplay.Display()
    except Exception:
        return False
    try:
        apply(connection, window_id, partial)
        return True
    finally:
        connection.close()
