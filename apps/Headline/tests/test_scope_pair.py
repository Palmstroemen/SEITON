"""Two Scopes side by side from the Headline (apps/Headline/scope_pair.py): the second start
shares the screen with the first, a third click starts none."""

import pytest

from apps.Headline.scope_pair import GIVE_UP_MS, LOOK_MS, ScopePair, device_room, halves, overlap

ROOM = (0, 40, 2560, 1400)
LEFT, RIGHT = (0, 40, 1280, 1400), (1280, 40, 1280, 1400)


class Windows:
    """A window manager's windows, bottom to top."""

    def __init__(self, **rects):
        self.rects = {int(k[1:]): v for k, v in rects.items()}
        self.order = list(self.rects)
        self.freed, self.fronted = [], []

    def scopes(self):
        return list(self.order)

    def rect(self, wid):
        return self.rects.get(wid)

    def free(self, wid):
        self.freed.append(wid)

    def place(self, wid, rect):
        assert wid in self.freed  # a maximised window takes no place
        self.rects[wid] = rect

    def front(self, wid):
        self.fronted.append(wid)

    def comes(self, wid, rect=ROOM):
        self.rects[wid] = rect
        self.order.append(wid)


class Clock:
    def __init__(self):
        self.calls = []

    def later(self, ms, call):
        self.calls.append(call)

    def tick(self, times=1):
        for _ in range(times):
            due, self.calls = self.calls, []
            for call in due:
                call()


def _pair(windows):
    clock, started = Clock(), []
    pair = ScopePair(windows, lambda: ROOM, clock.later)
    return clock, started, lambda: pair.open(lambda: started.append(1))


def test_the_first_scope_just_starts():
    windows = Windows()
    clock, started, click = _pair(windows)
    click()
    assert started == [1] and not clock.calls


def test_the_second_stands_beside_the_first():
    windows = Windows(w1=ROOM)
    clock, started, click = _pair(windows)
    click()
    clock.tick(3)
    assert started == [1] and windows.rects == {1: ROOM}  # nothing moves before it is there
    windows.comes(2)
    clock.tick(2)
    assert windows.rects == {1: LEFT, 2: RIGHT}
    assert windows.fronted == [1, 2]  # both in front, the new one active


def test_a_click_while_the_second_comes_starts_no_third():
    windows = Windows(w1=ROOM)
    clock, started, click = _pair(windows)
    click()
    click()
    assert started == [1]


def test_with_two_none_starts_and_both_come_side_by_side():
    windows = Windows(w1=ROOM, w2=ROOM)
    clock, started, click = _pair(windows)
    click()
    clock.tick()
    assert started == [] and windows.rects == {1: LEFT, 2: RIGHT} and windows.fronted == [1, 2]


def test_with_three_the_two_used_last():
    windows = Windows(w1=ROOM, w2=ROOM, w3=ROOM)
    clock, started, click = _pair(windows)
    click()
    clock.tick()
    assert started == [] and windows.rects == {1: ROOM, 2: LEFT, 3: RIGHT}


def test_each_keeps_its_side():
    windows = Windows(w1=(900, 40, 1600, 1400), w2=(0, 40, 1600, 1400))
    clock, _started, click = _pair(windows)
    click()
    clock.tick()
    assert windows.rects == {2: LEFT, 1: RIGHT}


def test_clear_of_each_other_they_keep_their_sizes():
    windows = Windows(w1=(0, 40, 1600, 1400), w2=(1600, 40, 960, 1400))
    before = dict(windows.rects)
    clock, started, click = _pair(windows)
    click()
    clock.tick()
    assert windows.rects == before and windows.fronted == [1, 2] and started == [] and windows.freed == []


def test_no_second_came_up_the_first_stays_and_the_next_click_tries_again():
    windows = Windows(w1=ROOM)
    clock, started, click = _pair(windows)
    click()
    clock.tick(GIVE_UP_MS // LOOK_MS + 2)
    assert not clock.calls and windows.rects == {1: ROOM} and windows.freed == []
    click()
    assert started == [1, 1]


def test_the_first_closed_meanwhile_the_new_one_stays_as_it_is():
    windows = Windows(w1=ROOM)
    clock, _started, click = _pair(windows)
    click()
    windows.order.remove(1)
    windows.comes(2)
    clock.tick(2)
    assert windows.rects[2] == ROOM and windows.freed == [] and not clock.calls


def test_a_start_that_fails_does_not_block_the_next_click():
    windows = Windows(w1=ROOM)
    clock = Clock()
    pair = ScopePair(windows, lambda: ROOM, clock.later)

    def broken():
        raise OSError("no python")
    with pytest.raises(OSError):
        pair.open(broken)
    started = []
    pair.open(lambda: started.append(1))
    assert started == [1]


def test_halves_leave_no_gap_on_an_odd_width():
    a, b = halves((10, 0, 101, 50))
    assert a == (10, 0, 50, 50) and b == (60, 0, 51, 50) and not overlap(a, b)


def test_the_room_in_device_pixels():
    # a second screen, twice as dense, a panel of 40 logical pixels at the top
    assert device_room((2560, 0, 1280, 720), (2560, 40, 1280, 680), 2.0) == (2560, 80, 2560, 1360)


def test_the_title_is_scopes():
    from pathlib import Path
    qml = (Path(__file__).resolve().parents[2] / "Scope" / "main.qml").read_text(encoding="utf-8")
    assert 'title: "Scope - " + Brand.NAME' in qml
