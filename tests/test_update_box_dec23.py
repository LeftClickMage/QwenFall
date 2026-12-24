"""23 December, live in Zen, compact, in a short window: the browser's own box "Update available" came up between two
exams. It held the tabs over the page and was taken for the window, so no question was found."""

import asyncio
from types import SimpleNamespace

import pytest

from qwenfall.brain.sheet import update_box
from qwenfall.brain.steps import Steps


def el(role, name, x, y, w, h):
    return {"role": role, ("title" if role == "AXButton" else "value"): name, "x": x, "y": y, "w": w, "h": h}


BOX = [el("AXStaticText", "Update available", 45, 99, 92, 14), el("AXStaticText", "Download the latest version of Zen.", 45, 121, 187, 14),
    el("AXButton", "Dismiss", 231, 146, 63, 28), el("AXButton", "Download", 299, 146, 75, 28)]  # fmt: skip
PAGE = [el("AXStaticText", "What is 6 times 7?", 60, 240, 300, 20), el("AXButton", "Submit", 60, 400, 80, 30)]


def test_the_box_is_known_by_its_own_words():
    assert update_box([*PAGE, *BOX])["title"] == "Dismiss"
    restart = [el("AXStaticText", "Restart to update Zen", 45, 99, 150, 14), el("AXButton", "Not Now", 231, 146, 63, 28), el("AXButton", "Restart and Restore", 299, 146, 120, 28)]
    assert update_box(restart)["title"] == "Not Now"


@pytest.mark.parametrize("controls", [PAGE, BOX[:2], BOX[2:], [BOX[0], BOX[3]], [BOX[0], BOX[2]], [{**b, "y": b["y"] + 400} for b in BOX],
    [el("AXStaticText", "Homework 3 was updated", 45, 99, 92, 14), *BOX[2:]]])  # fmt: skip
def test_nothing_else_is(controls):
    assert update_box(controls) is None


def brain(task, app="Zen", mended=True):
    sent, now = [], [[*PAGE, *BOX]]

    async def execute(cmd, frame):
        sent.append(cmd)
        if mended:
            now[0] = PAGE
        return SimpleNamespace(error=None)

    async def controls(frame):
        return now[0]

    b = Steps.__new__(Steps)
    b.task, b.cfg, b.controls, b._reading = task, SimpleNamespace(guide=False), controls, None
    b.frontmost_app, b._windows, b._controls_now, b._stopping, b._log = lambda: app, lambda: [[0, 35, 602, 559]], controls, lambda: False, lambda *a, **k: None
    b.executor, b.ring = SimpleNamespace(execute=execute), SimpleNamespace(newest=lambda: None)
    asyncio.run(b._tabs_aside(SimpleNamespace(width=1568, height=1018)))
    return sent


def test_it_is_closed_with_dismiss_and_never_with_download():
    (cmd,) = brain("solve the question on screen")
    assert cmd.raw.startswith("click 262 160") and cmd.args["name"] == "Dismiss"


@pytest.mark.parametrize("task", ["update Zen", "download the update", "tell me the answer, don't click anything", "don’t touch anything, what does it say"])
def test_it_is_left_there(task):
    assert brain(task) == []


def test_only_in_a_browser_that_has_it():
    assert brain("solve the question on screen", app="Safari") == []


def test_the_box_is_not_the_window():
    b = Steps.__new__(Steps)
    box, page, login = [8, 44, 390, 112], [0, 35, 602, 559], [300, 200, 440, 520]
    for wins, kept in (([box, page], [page]), ([login, [0, 35, 1560, 940]], [login, [0, 35, 1560, 940]]), ([box], [box]), ([[620, 40, 700, 150], page], [[620, 40, 700, 150], page])):
        b.app_windows = lambda wins=wins: wins
        assert b._windows() == kept
