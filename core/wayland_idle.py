# wayland_idle.py - the idle notice of Wayland (ext-idle-notify-v1), for the clock
#
# See "Designdocument Time.md", 4.2. Under Wayland only a Wayland client may ask how long no
# input came, and only by notice: "idled" after a time without input, "resumed" at the next one.
# KWin (Plasma 6.8) answers the freedesktop GetSessionIdleTime with NotSupported, so the
# Headline, running in the session, asks here and tells the clock (apps/Headline/idle_report.py).
#
# Its own connection to the compositor, through libwayland-client with ctypes: it works whether
# the Headline's Qt runs on Wayland or on XWayland, and needs no compiled module. Version 2 of
# the protocol: get_input_idle_notification, input only - a video's idle inhibitor does not hold
# it; the clock asks about videos itself (clock_sources.Inhibited).
#
# Security: the compositor says "idled" and "resumed", nothing about which keys or where the
# pointer is.

from __future__ import annotations

import ctypes
import ctypes.util
import os
from typing import Callable, Optional

NOTIFIER = "ext_idle_notifier_v1"
NOTIFICATION = "ext_idle_notification_v1"
SEAT = "wl_seat"
NEEDED_VERSION = 2  # get_input_idle_notification

# Requests by number (their order in the protocol XML).
_DISPLAY_GET_REGISTRY = 1
_REGISTRY_BIND = 0
_NOTIFIER_DESTROY = 0
_NOTIFIER_GET_INPUT_IDLE_NOTIFICATION = 2
_NOTIFICATION_DESTROY = 0
_SEAT_RELEASE = 3  # wl_seat version 5 and later


class _Message(ctypes.Structure):
    pass


class _Interface(ctypes.Structure):
    pass


_Message._fields_ = [("name", ctypes.c_char_p), ("signature", ctypes.c_char_p),
                     ("types", ctypes.POINTER(ctypes.POINTER(_Interface)))]
_Interface._fields_ = [("name", ctypes.c_char_p), ("version", ctypes.c_int),
                       ("method_count", ctypes.c_int), ("methods", ctypes.POINTER(_Message)),
                       ("event_count", ctypes.c_int), ("events", ctypes.POINTER(_Message))]

_GLOBAL = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p,
                           ctypes.c_uint32)
_GLOBAL_REMOVE = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32)
_EVENT = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p)


def load_library() -> Optional[ctypes.CDLL]:
    found = ctypes.util.find_library("wayland-client") or "libwayland-client.so.0"
    try:
        library = ctypes.CDLL(found)
    except OSError:
        return None
    V = ctypes.c_void_p
    library.wl_display_connect.restype = V
    library.wl_display_connect.argtypes = [ctypes.c_char_p]
    library.wl_proxy_marshal_flags.restype = V  # variadic: arguments are given typed
    library.wl_proxy_add_listener.argtypes = [V, V, V]
    library.wl_proxy_add_listener.restype = ctypes.c_int
    library.wl_proxy_destroy.argtypes = [V]
    for name in ("wl_display_roundtrip", "wl_display_dispatch", "wl_display_flush", "wl_display_get_fd"):
        getattr(library, name).argtypes = [V]
        getattr(library, name).restype = ctypes.c_int
    library.wl_display_disconnect.argtypes = [V]
    return library


class _Protocol:
    """The two interfaces of ext-idle-notify-v1, as libwayland wants them described; kept
    alive as long as the connection (libwayland holds pointers into them)."""

    def __init__(self, library: ctypes.CDLL) -> None:
        self.seat = _Interface.in_dll(library, "wl_seat_interface")
        self.registry = _Interface.in_dll(library, "wl_registry_interface")
        self.no_types = (ctypes.POINTER(_Interface) * 3)()
        self.notification = _Interface()
        self.notifier = _Interface()
        self.notification_requests = self._messages([(b"destroy", b"")])
        self.notification_events = self._messages([(b"idled", b""), (b"resumed", b"")])
        self.notification.name, self.notification.version = NOTIFICATION.encode(), NEEDED_VERSION
        self.notification.method_count, self.notification.methods = 1, self.notification_requests
        self.notification.event_count, self.notification.events = 2, self.notification_events
        # get_*_notification(new_id ext_idle_notification_v1, uint timeout, object wl_seat)
        self.get_types = (ctypes.POINTER(_Interface) * 3)(ctypes.pointer(self.notification), None,
                                                          ctypes.pointer(self.seat))
        self.notifier_requests = self._messages([(b"destroy", b""), (b"get_idle_notification", b"nuo"),
                                                 (b"get_input_idle_notification", b"2nuo")],
                                                {1: self.get_types, 2: self.get_types})
        self.notifier.name, self.notifier.version = NOTIFIER.encode(), NEEDED_VERSION
        self.notifier.method_count, self.notifier.methods = 3, self.notifier_requests
        self.notifier.event_count, self.notifier.events = 0, None

    def _messages(self, pairs, types=None):
        messages = (_Message * len(pairs))()
        for index, (name, signature) in enumerate(pairs):
            messages[index].name, messages[index].signature = name, signature
            messages[index].types = (types or {}).get(index, self.no_types)
        return messages


class IdleNotifier:
    """One notice "idled" after seconds without input, "resumed" at the next input. Its fileno()
    becomes readable when the compositor said something: then dispatch() calls the callbacks."""

    def __init__(self, library, display, protocol, registry, seat, seat_version, notifier, notification,
                 keep) -> None:
        self._library, self._display, self._protocol = library, display, protocol
        self._registry, self._seat, self._seat_version = registry, seat, seat_version
        self._notifier, self._notification = notifier, notification
        self._keep = keep  # the callbacks: libwayland calls into them

    @classmethod
    def connect(cls, seconds: float, on_idle: Callable[[], None], on_resume: Callable[[], None],
                load: Callable[[], Optional[ctypes.CDLL]] = load_library) -> Optional["IdleNotifier"]:
        """None without a Wayland session, without libwayland, or without the protocol
        (version 2) in this compositor."""
        if not os.environ.get("WAYLAND_DISPLAY"):
            return None
        library = load()
        if library is None:
            return None
        display = library.wl_display_connect(None)
        if not display:
            return None
        V, U = ctypes.c_void_p, ctypes.c_uint32
        protocol = _Protocol(library)
        found = {}

        def on_global(_data, _registry, name, interface, version):
            found[interface.decode(errors="replace")] = (name, version)

        keep = [_GLOBAL(on_global), _GLOBAL_REMOVE(lambda *_: None)]
        registry_listener = (ctypes.c_void_p * 2)(*[ctypes.cast(f, ctypes.c_void_p).value for f in keep])
        keep.append(registry_listener)
        registry = library.wl_proxy_marshal_flags(V(display), U(_DISPLAY_GET_REGISTRY), ctypes.byref(protocol.registry),
                                                  U(1), U(0), V(None))
        if not registry or library.wl_proxy_add_listener(registry, registry_listener, None) != 0 \
                or library.wl_display_roundtrip(display) < 0:
            library.wl_display_disconnect(display)
            return None
        if SEAT not in found or found.get(NOTIFIER, (0, 0))[1] < NEEDED_VERSION:
            library.wl_proxy_destroy(registry)
            library.wl_display_disconnect(display)
            return None

        def bind(interface, version):
            name = found[interface.name.decode()][0]
            return library.wl_proxy_marshal_flags(V(registry), U(_REGISTRY_BIND), ctypes.byref(interface), U(version),
                                                  U(0), U(name), ctypes.c_char_p(interface.name), U(version), V(None))

        seat_version = min(found[SEAT][1], 5)
        seat = bind(protocol.seat, seat_version)
        notifier = bind(protocol.notifier, NEEDED_VERSION)
        notification = library.wl_proxy_marshal_flags(
            V(notifier), U(_NOTIFIER_GET_INPUT_IDLE_NOTIFICATION), ctypes.byref(protocol.notification),
            U(NEEDED_VERSION), U(0), V(None), U(max(1, int(seconds * 1000))), V(seat))
        events = [_EVENT(lambda *_: on_idle()), _EVENT(lambda *_: on_resume())]
        listener = (ctypes.c_void_p * 2)(*[ctypes.cast(f, ctypes.c_void_p).value for f in events])
        keep += events + [listener]
        if not (seat and notifier and notification) \
                or library.wl_proxy_add_listener(notification, listener, None) != 0 \
                or library.wl_display_flush(display) < 0:
            library.wl_display_disconnect(display)
            return None
        return cls(library, display, protocol, registry, seat, seat_version, notifier, notification, keep)

    def fileno(self) -> int:
        return self._library.wl_display_get_fd(self._display)

    def dispatch(self) -> bool:
        """Read what the compositor said and call the callbacks; False when the connection broke."""
        if self._display is None:
            return False
        if self._library.wl_display_dispatch(self._display) < 0:
            return False
        return self._library.wl_display_flush(self._display) >= 0

    def close(self) -> None:
        if self._display is None:
            return
        library, V, U = self._library, ctypes.c_void_p, ctypes.c_uint32
        library.wl_proxy_marshal_flags(V(self._notification), U(_NOTIFICATION_DESTROY), None, U(NEEDED_VERSION),
                                       U(1))  # WL_MARSHAL_FLAG_DESTROY
        library.wl_proxy_marshal_flags(V(self._notifier), U(_NOTIFIER_DESTROY), None, U(NEEDED_VERSION), U(1))
        if self._seat_version >= 5:
            library.wl_proxy_marshal_flags(V(self._seat), U(_SEAT_RELEASE), None, U(self._seat_version), U(1))
        else:
            library.wl_proxy_destroy(self._seat)
        library.wl_proxy_destroy(self._registry)
        library.wl_display_flush(self._display)
        library.wl_display_disconnect(self._display)
        self._display = None
