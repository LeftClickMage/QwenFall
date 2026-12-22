"""A click that did nothing is not made again at the same spot: the model takes
a closer look first (brain/zoom.py)."""

import asyncio
import io

import pytest
from PIL import Image

from brain_host import as_brain_host
from qwenfall.brain.zoom import look_closer, part_of, read_point
from qwenfall.commands import NORM1000, parse_line, tidy_click
from qwenfall.types import Frame
from test_brain import _live, _screen_moves_after_each_action

A = "click 687 109\n"
DONE = 'done "ok"\n'


def picture(w=1280, h=831):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), "white").save(buf, "JPEG")
    return buf.getvalue()


class Looks:
    """Answers closer looks, and keeps what it was shown."""

    def __init__(self, reply):
        self.reply, self.shown = reply, []

    async def stream(self, messages, images=(), max_tokens=0, stop=None):
        self.shown.append((messages, images))
        yield self.reply


@pytest.fixture(autouse=True)
def mac(monkeypatch):
    as_brain_host(monkeypatch, "macos")


def run(script, spot, monkeypatch, task="click the Archive button", moves=False, setup=None):
    brain, provider, _, _ = _live(script, early_done_threshold=None, verify_done=False, platform="macos")
    provider.looks_closer = True
    looked = []

    async def closer(_provider, _space, _task, _steps, _frame, x, y):
        looked.append((x, y))
        return spot

    monkeypatch.setattr("qwenfall.brain.loop.look_closer", closer)
    if moves:
        _screen_moves_after_each_action(brain)
    if setup:
        setup(brain)
    result = asyncio.run(brain.run(task))
    told = [c["messages"][1].content for c in provider.calls]
    return result, told, [c.raw for c in brain._ran], looked


def test_the_second_click_goes_where_the_closer_look_says(monkeypatch):
    result, _, ran, looked = run([A, A, DONE], (720, 109), monkeypatch)
    assert result.status == "done" and looked == [(687, 109)]
    assert [r.split()[1:3] for r in ran] == [["687", "109"], ["720", "109"]]


@pytest.mark.parametrize("spot", [None, (689, 110)])
def test_the_same_spot_is_not_clicked_again(spot, monkeypatch):
    _, told, ran, looked = run([A, A, DONE], spot, monkeypatch)
    assert ran == [A.strip()] and looked == [(687, 109)]
    assert "Not clicked again: click 687 109" in told[2]


def test_a_dead_spot_is_looked_at_once(monkeypatch):
    _, _, ran, looked = run([A, A, A + "wait 1\n", DONE], None, monkeypatch)
    assert ran.count(A.strip()) == 1 and len(looked) == 1


def test_a_first_click_and_one_elsewhere_are_not_looked_at(monkeypatch):
    _, _, ran, looked = run([A, "click 300 300\n", DONE], (1, 1), monkeypatch)
    assert len(ran) == 2 and looked == []


def test_asked_for_clicks_are_left_alone(monkeypatch):
    _, _, ran, looked = run([A, A, DONE], (1, 1), monkeypatch, task="press + three times")
    assert ran == [A.strip()] * 2 and looked == []


def test_part_stays_inside_the_frame():
    f = Frame(b"", 1000, 800, 0.0)
    assert part_of(f, 0, 0) == (0, 0, 500, 400)
    assert part_of(f, 999, 799) == (500, 400, 500, 400)
    assert part_of(f, 500, 400) == (250, 200, 500, 400)


@pytest.mark.parametrize(
    ("reply", "point"),
    [
        ("500 250", (0.5, 0.25)),
        ("(500, 250)", (0.5, 0.25)),
        ("click 500 250", (0.5, 0.25)),
        ("none", None),
        ("5000 1", None),
    ],
)
def test_read_point(reply, point):
    assert read_point(reply, 1000, 1000) == point


@pytest.mark.parametrize(("space", "reply"), [(NORM1000, "500 500"), ("pixel", "320 208")])
def test_the_answer_is_put_back_on_the_whole_screen(space, reply):
    p = Looks(reply)
    f = Frame(picture(), 1280, 831, 0.0)
    x, y = asyncio.run(look_closer(p, space, "t", "", f, 1200, 800))
    assert abs(x - 960) <= 1 and abs(y - 623) <= 1
    (_, [cut]) = p.shown[0]
    assert (cut.width, cut.height) == (640, 416)


@pytest.mark.parametrize(
    "line", ["click 695 143 left click", 'click 217 834 "left" "x1"', "click 24 153 [left]", "click 24 153"]
)
def test_dressed_up_clicks_run(line):
    cmd = parse_line(tidy_click(line))
    assert cmd.verb == "click" and cmd.args["x"] == int(line.split()[1])
