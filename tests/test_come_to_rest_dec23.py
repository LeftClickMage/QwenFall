"""A page that is still gliding after a scroll. 23 December: "Show transcript" was read at one place, and the click there
opened the channel: its "Videos" button had come under it."""

import asyncio

import pytest

from brain_host import as_brain_host
from qwenfall.brain.loop import ActionTiming
from qwenfall.commands import parse_line
from qwenfall.types import Frame
from test_brain import DISPLAY, _live
from test_click_effect import H, W, shot


def page(y):
    return [
        {"role": "AXButton", "title": "Show transcript", "x": 60, "y": y, "w": 140, "h": 36},
        {"role": "AXButton", "title": "Videos", "x": 60, "y": y + 120, "w": 90, "h": 36},
        {"role": "AXStaticText", "value": "Transcript", "x": 60, "y": y - 30, "w": 90, "h": 16},
    ]


def click(monkeypatch, places, before="scroll 400 400 0 800", placed=True):
    """`places`: where "Show transcript" is each time the app is asked."""
    as_brain_host(monkeypatch, "macos")
    brain, _, _, _ = _live(["done\n"], early_done_threshold=None, verify_done=False, platform="macos")
    frame = Frame(shot(window=True), W, H, 0.0, display=DISPLAY)
    brain.ring.push(frame)
    brain.task, sent, asked = "what is this video about?", [], []

    async def listed(_frame):
        asked.append(1)
        return page(places[min(len(asked), len(places)) - 1])

    async def execute(cmd, _frame):
        sent.append((cmd.verb, cmd.args["y"]))
        return await run(cmd, _frame)

    run, brain.executor.execute, brain.controls = brain.executor.execute, execute, listed
    brain._ran = [parse_line(before, width=W, height=H)] if before else []
    brain._placed = placed
    line = f'click 130 {places[0] + 18} "Show transcript"'
    asyncio.run(brain._dispatch(parse_line(line, width=W, height=H), ActionTiming(1, 1, line, 0, 0, 0, 0, 0), frame))
    return [y for verb, y in sent if verb == "click"], len(asked)


def test_the_click_follows_the_button(monkeypatch):
    ys, asked = click(monkeypatch, [700, 640, 590, 580, 580])
    assert ys == [598] and asked >= 5


def test_a_page_that_stands_still_costs_one_look(monkeypatch):
    assert click(monkeypatch, [700, 700]) == ([718], 2)


@pytest.mark.parametrize("kw", [{"before": "wait 500"}, {"before": ""}])
def test_only_after_a_scroll(monkeypatch, kw):
    ys, asked = click(monkeypatch, [700, 640, 590, 580], **kw)
    assert ys == [718] and asked <= 1
