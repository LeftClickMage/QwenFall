"""23 December, the owner: "skip to where he says ..." went to the right place, but the page stayed down at the
transcript. It is read as text, so the page goes back up to the player at once, before its lines are gone through."""

import asyncio

import pytest

from qwenfall.brain import steps
from test_video_asks import Model, Page, el


class Down(Page):
    """The list of the transcript takes the scroll for itself when the pointer is on it (`stuck`: in the margin too)."""

    stuck, seen_at_model = 0, None
    _player_shows = steps.Steps._player_shows

    def _windows(self):
        return [[0, 40, 720, 860]]

    async def controls(self, frame):
        bar = [{**el("", 20, 400, "AXSlider", value="2 of 843"), "w": 560}] if self.depth < 300 else []
        return [*await super().controls(frame), *bar]

    def act(self, cmd, line):
        if cmd.verb == "scroll" and self.state == "lines" and self.stuck > 0:
            self.stuck -= 1
            return
        super().act(cmd, line)


def go(task, model, stuck=0, **kw):
    page = Down(task, model, **kw)
    page.stuck = stuck
    end = asyncio.run(page.go())
    return end, page


@pytest.mark.parametrize("task, said", [("skip to where he talks about the battery", "0:05"), ("What does he say about the battery?", "It is good."), ("Summarize this video", "About words.")])
@pytest.mark.parametrize("stuck", [0, 1])
def test_the_page_is_back_at_the_player(task, said, stuck):
    end, page = go(task, Model(said), stuck)
    assert end and page.state == "lines" and page.depth == 0, page.ran
    pressed = next(i for i, r in enumerate(page.ran) if "Show transcript" in r)
    ups = [r for r in page.ran[pressed:] if r.endswith("-9000")]
    assert len(ups) == 1 + stuck
    assert int(ups[0].split()[1]) > 480 and (not stuck or int(ups[1].split()[1]) == 250)  # the margin, then the middle


def test_it_is_not_scrolled_for_ever():
    end, page = go("skip to where he talks about the battery", Model("0:05"), stuck=99)
    assert end and sum(r.endswith("-9000") for r in page.ran) == 3  # one before, two after


def test_also_when_there_is_no_transcript():
    end, page = go("Summarize this video", Model("no"), has_transcript=False)
    assert end == 'done "answered"' and page.depth == 0
