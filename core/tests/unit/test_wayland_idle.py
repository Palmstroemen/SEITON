"""The idle notice of Wayland (core/wayland_idle.py, ext-idle-notify-v1): after a time without
input the compositor says "idled", at the next input "resumed" - never which input. Without a
Wayland session, its library or the protocol there is simply no notifier. The run against a
real compositor touches the desktop's session: it runs only when asked for
(SEITON_WAYLAND_TEST=1, in the test VM)."""

import os
import select
import time

import pytest

from core import wayland_idle as wi


def test_without_a_wayland_session_there_is_no_notifier(monkeypatch):
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    assert wi.IdleNotifier.connect(60, on_idle=lambda: None, on_resume=lambda: None) is None


def test_without_its_library_there_is_no_notifier(monkeypatch):
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-test-none")
    assert wi.IdleNotifier.connect(60, on_idle=lambda: None, on_resume=lambda: None,
                                   load=lambda: None) is None


def test_a_display_one_cannot_reach_is_no_notifier(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-not-there")
    if wi.load_library() is None:
        pytest.skip("libwayland-client is not installed")
    assert wi.IdleNotifier.connect(60, on_idle=lambda: None, on_resume=lambda: None) is None


@pytest.mark.skipif(os.environ.get("SEITON_WAYLAND_TEST") != "1",
                    reason="needs a real Wayland session (SEITON_WAYLAND_TEST=1, test VM)")
def test_the_compositor_says_idled_after_the_time_without_input():
    heard = []
    notifier = wi.IdleNotifier.connect(2, on_idle=lambda: heard.append("idled"),
                                       on_resume=lambda: heard.append("resumed"))
    assert notifier is not None, "no ext_idle_notifier_v1 (version 2) in this session"
    try:
        end = time.monotonic() + 6
        while time.monotonic() < end and not heard:
            if select.select([notifier.fileno()], [], [], 0.5)[0]:
                assert notifier.dispatch()
        assert heard[:1] == ["idled"]
    finally:
        notifier.close()
