"""26 December: the player's bar stands still while its buttons are hidden, and the keys of a skip can get lost. "Skipped to 10:00"
was said of a video at 13:35, and "Skipped" of one that had no bar on the screen at all."""

import asyncio
import time
from types import SimpleNamespace

import pytest

from qwenfall.brain import steps
from qwenfall.skips import Landing, Skip, pressed
from qwenfall.types import Frame

UNCHECKED = 'say "I pressed the keys for the skip, but I could not check where the video is now."'


class Player(steps.Steps):
    """A video of 40 minutes. Its bar follows only while it is `awake`; two moves of the pointer over it wake it."""

    def __init__(self, at, speed=1.0, awake=False, lost=False, wakes=True, rate=0.0):
        self.at, self.speed, self.awake, self.lost, self.wakes, self.rate = at, speed, awake, lost, wakes, rate
        self.bar, self.turns, self.sent, self.moves, self._screens, self._clicks = at, 0, [], 0, 0, []
        self.frame = Frame(b"", 1568, 1018, 0.0)
        self.ring = SimpleNamespace(newest=lambda: self.frame)

    async def _controls_now(self, _frame):
        if self.awake:
            self.bar = self.at
        return [{"role": "AXSlider", "title": "Seek slider", "x": 800, "y": 734, "w": 700, "h": 7, "value": f"{int(self.bar)} of 2400"}]

    def _log(self, *_a, **_k):
        pass

    def _stopping(self):
        return False

    async def skip(self, skip):
        written = await self._skip_keys(skip, self.frame)
        while True:
            self.turns += 1
            assert self.turns < 9, self.sent
            for line in written.split("\n"):
                if line.startswith(("done", "say")):
                    return line
                self.sent.append(line)
                if line.startswith("move "):
                    x, y = (int(n) for n in line.split()[1:])
                    assert 800 < x * 1.568 < 1500 and 200 < y * 1.018 < 734, line  # over the picture, on the screen's grid of 1000
                    self.moves += 1
                    self.awake = self.awake or self.wakes and self.moves >= 2
                elif line.startswith("press") and not self.lost:
                    self.at = 0 if line == "press 0" else self.at + pressed([line]) * self.speed
            self.at += self.rate
            written = await self._skip_checked(self.frame)


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    real = asyncio.sleep
    monkeypatch.setattr("qwenfall.brain.steps.asyncio.sleep", lambda s: real(0))


@pytest.mark.parametrize("speed", [1, 2, 0.5])
@pytest.mark.parametrize(("was", "goal"), [(400, 600), (100, 630), (300, 320), (500, 520), (0, 600), (280, 300), (900, 60)])
def test_a_bar_that_stood_still_is_woken_before_any_more_keys(was, goal, speed):
    page = Player(was, speed)
    assert asyncio.run(page.skip(Skip(goal))).startswith("done") and abs(page.at - goal) <= 5, page.sent
    assert page.moves == 2


@pytest.mark.parametrize(("was", "goal"), [(400, 600), (900, 60), (3, 5)])
def test_a_good_skip_takes_no_turn_more(was, goal):
    page = Player(was, awake=True)
    assert asyncio.run(page.skip(Skip(goal))) == f'done "{Skip(goal).words()}"' and page.turns == 2 and not page.moves


@pytest.mark.parametrize("by", [5, 30, 60, -10, -60])
def test_a_good_skip_from_here_is_woken_once_only(by):
    page = Player(400)
    assert asyncio.run(page.skip(Skip(by, by=True))) == f'done "{Skip(by, by=True).words()}"'
    assert page.at == 400 + by and page.turns == 3 and page.moves == 2


@pytest.mark.parametrize("rate", [0, 1, 2])  # paused, playing, at double speed
@pytest.mark.parametrize("skip", [Skip(60, by=True), Skip(-60, by=True), Skip(600)])
def test_keys_that_were_lost_are_told(monkeypatch, skip, rate):
    clock = iter(range(100000))
    monkeypatch.setattr(steps, "time", SimpleNamespace(monotonic=lambda: next(clock) / 4))
    page = Player(400, lost=True, rate=rate)
    assert asyncio.run(page.skip(skip)) == UNCHECKED and page._landing is None


def test_a_bar_that_never_wakes_is_told_and_gets_no_keys():
    page = Player(400, wakes=False)
    assert asyncio.run(page.skip(Skip(600))) == UNCHECKED and page.at == 600


def test_no_bar_after_the_way_up_is_told():
    page = Player(400)

    async def none(_frame):
        return []

    page._controls_now = none
    page._landing = Landing(633, 0, 630, 'done "Skipped to 10:33"', 2400, time.monotonic(), seen=400)
    first, then = (asyncio.run(page._skip_checked(page.frame)) for _ in range(2))
    assert first.startswith("scroll") and then == UNCHECKED and page._landing is None
