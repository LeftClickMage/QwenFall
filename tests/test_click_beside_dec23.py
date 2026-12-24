"""A click that the model aims past the windows of the app in front. 23 December: "can you quit the quiz" and "resume the
video", with neither on the screen, each pressed a button in another app's window."""

import asyncio

import pytest

from brain_host import as_brain_host
from qwenfall.brain.loop import _ELSEWHERE
from qwenfall.types import Frame
from test_brain import DISPLAY, _live
from test_click_effect import H, W, shot

WINDOW = [100, 60, 800, 600]
PAGE = [{"role": "AXButton", "title": "Reload", "x": 120, "y": 70, "w": 30, "h": 20}]
MENU = {"role": "AXMenuItem", "title": "Copy Link", "x": 905, "y": 500, "w": 160, "h": 22, "layer": "menu"}


def run(monkeypatch, script, task, controls=PAGE, windows=(WINDOW,)):
    as_brain_host(monkeypatch, "macos")
    brain, provider, _, _ = _live(script, early_done_threshold=None, verify_done=False, platform="macos")
    brain.ring.push(Frame(shot(window=True), W, H, 0.0, display=DISPLAY))
    execute, clicked = brain.executor.execute, []

    async def then(cmd, frame):
        if cmd.verb == "click":
            clicked.append((cmd.args["x"], cmd.args["y"]))
        return await execute(cmd, frame)

    async def listed(_frame):
        return list(controls)

    brain.executor.execute, brain.controls, brain.app_windows = then, listed, lambda: [list(w) for w in windows]
    asyncio.run(brain.run(task))
    return clicked, "\n".join(c["messages"][-1].content for c in provider.calls[1:])


def test_it_is_held_back_and_told_why(monkeypatch):
    clicked, told = run(monkeypatch, ["click 1200 780\n", 'done "There is no quiz on the screen"\n'], "can you quit the quiz")
    assert clicked == [] and "outside the windows of the app in front" in told


@pytest.mark.parametrize(
    ("line", "task", "kw"),
    [
        ("click 400 300\n", "can you quit the quiz", {}),  # in the window
        ("click 960 510\n", "copy the link", {"controls": [*PAGE, MENU]}),  # a menu that reaches out of it
        ("click 1200 780\n", "click the Reply button in the notification", {}),  # not in any app's window, and asked for
        ("click 640 10\n", "open the Edit menu", {}),  # the menu bar
        ("click 1200 780\n", "can you quit the quiz", {"windows": ()}),  # no window is known: as before
        ("click 1200 780\n", "can you quit the quiz", {"controls": []}),
    ],
)
def test_other_clicks_go_through(monkeypatch, line, task, kw):
    clicked, _ = run(monkeypatch, [line, 'done "ok"\n'], task, **kw)
    assert len(clicked) == 1


def test_what_says_that_it_is_elsewhere():
    for task in ("click Send in the window on the right", "press OK in that dialog", "close the notification", "pause the small video"):
        assert _ELSEWHERE.search(task), task
    for task in ("quit the quiz", "resume the video", "press the blue button", "log in", "open the settings of this page"):
        assert not _ELSEWHERE.search(task), task
