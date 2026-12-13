"""The dead man's key (core/caps_lock.py; 2026-12-13): Caps Lock pressed twice means "I work
here". No program may read another window's keys (Wayland), but the Caps Lock lamp is a file
everybody may read: two turns of it within a second are the double press."""

from pathlib import Path

from core import caps_lock as cl


def test_the_lamps_are_found_and_read(tmp_path):
    for name, value in (("input3::capslock", "0"), ("input9::capslock", "1"), ("input3::numlock", "1")):
        (tmp_path / name).mkdir()
        (tmp_path / name / "brightness").write_text(value + "\n")
    lamps = cl.lamps(tmp_path)
    assert [p.parent.name for p in lamps] == ["input3::capslock", "input9::capslock"]
    assert cl.is_on(lamps) is True  # one keyboard has it on
    assert cl.is_on([tmp_path / "gone" / "brightness"]) is None
    assert cl.lamps(tmp_path / "none") == []


def test_two_turns_within_the_window_are_a_double_press():
    press = cl.DoublePress(window=1.0)
    assert not press.feed(False, 0.0)
    assert not press.feed(True, 0.2)   # on: once
    assert press.feed(False, 0.5)      # off again: twice - and Caps Lock is as before
    assert not press.feed(False, 0.6)


def test_turns_too_far_apart_are_not():
    press = cl.DoublePress(window=1.0)
    press.feed(False, 0.0)
    press.feed(True, 0.2)
    assert not press.feed(False, 1.5)  # over a second apart: typing in capitals, not a sign
    assert press.feed(True, 1.9)  # 1.5 and 1.9: a pair of its own


def test_three_quick_turns_are_one_press():
    press = cl.DoublePress(window=1.0)
    press.feed(False, 0.0)
    press.feed(True, 0.1)
    assert press.feed(False, 0.2)
    assert not press.feed(True, 0.3)  # begins a new pair
