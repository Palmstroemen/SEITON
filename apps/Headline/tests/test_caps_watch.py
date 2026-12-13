"""The dead man's key in the Headline (apps/Headline/caps_watch.py; 2026-12-13): it watches the
Caps Lock lamp and, at a double press, drops "here" for the clock and says so (the stopwatch
flashes). No Qt timer runs here: look() is called."""

from pathlib import Path

from apps.Headline import caps_watch as cw_
from core import clock_widget as cw


def _lamp(tmp_path, value):
    lamp = tmp_path / "leds" / "input3::capslock"
    lamp.mkdir(parents=True, exist_ok=True)
    (lamp / "brightness").write_text(value)
    return lamp / "brightness"


def test_a_double_press_tells_the_clock_here(tmp_path):
    lamp = _lamp(tmp_path, "0")
    clock = tmp_path / "seiton-clock"
    times = iter([0.0, 0.2, 0.4, 0.6])
    watch = cw_.CapsWatch([lamp], clock, now=lambda: next(times))
    pressed = []
    watch.pressed.connect(lambda: pressed.append(True))
    watch.look()
    lamp.write_text("1")
    watch.look()
    lamp.write_text("0")
    watch.look()
    assert pressed == [True]
    assert cw.take_commands(clock) == ["here"]
    watch.look()
    assert pressed == [True]  # once


def test_without_a_lamp_there_is_no_watch(tmp_path):
    assert cw_.CapsWatch.start(tmp_path / "seiton-clock", root=tmp_path / "no-leds") is None
