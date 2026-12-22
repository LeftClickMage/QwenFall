"""Did the click do something (brain/effect.py)? From the pictures before and
after it, and from what the app says is selected."""

import asyncio
import io

import pytest
from PIL import Image, ImageDraw

from brain_host import as_brain_host
from qwenfall.brain.effect import changed, only_selects, selected_at
from qwenfall.brain.loop import ASKS_STEPS
from qwenfall.types import Frame
from test_brain import DISPLAY, _live

W, H = 1280, 831
CLICK = "click 464 309\n"
ROW = (400, 296, 560, 324)  # the folder in the sidebar


def shot(row=None, video=0, window=False, speck=False):
    im = Image.new("RGB", (W, H), (30, 32, 34))
    d = ImageDraw.Draw(im)
    if window:
        d.rectangle((200, 100, 1000, 700), fill=(60, 60, 64))
    if row:
        d.rounded_rectangle(ROW, 6, fill=row)
    if video:
        d.rectangle((700, 400, 1100, 650), fill=(video, 255 - video, 90))
    if speck:
        d.rectangle((1200, 800, 1204, 810), fill="white")
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=80)
    return buf.getvalue()


def frames(*jpegs, start=0.0):
    return [Frame(j, W, H, start + i / 4) for i, j in enumerate(jpegs)]


YELLOW = (240, 180, 60)


@pytest.mark.parametrize(
    ("before", "after", "did"),
    [
        ([shot()], [shot(row=YELLOW)], True),  # the folder lights up
        ([shot()], [shot()], False),
        ([shot(), shot(window=True)], [shot(window=True, row=YELLOW)] * 2, True),  # its window had just opened
        ([shot(video=10), shot(video=90)], [shot(video=170), shot(video=250)], False),  # only a video goes on
        ([shot(video=10), shot(video=90)], [shot(video=170, row=YELLOW), shot(video=250, row=YELLOW)], True),
        ([shot()], [shot(window=True)], True),  # a window opens
        ([shot()], [shot(speck=True)], False),  # a clock ticks in the corner
        ([Frame], [Frame], None),
    ],
)
def test_what_the_pictures_say(before, after, did):
    if did is None:
        assert changed(frames(b"x"), frames(b"y"), 464, 309) is None
        assert changed([], frames(shot()), 464, 309) is None
    else:
        assert changed(frames(*before), frames(*after, start=5), 464, 309) is did


CALC = {"role": "AXStaticText", "value": "Calc 3", "x": 440, "y": 300, "w": 60, "h": 18}


def folders(selected):
    row = {"role": "AXRow", "x": 400, "y": 296, "w": 160, "h": 28}
    return [{**el, "selected": True} if selected else el for el in (row, CALC)]


def test_the_name_comes_from_the_text_in_the_row():
    assert selected_at(folders(True), 464, 309)["value"] == "Calc 3"
    assert selected_at(folders(False), 464, 309) is None and selected_at(folders(True), 464, 400) is None


@pytest.mark.parametrize(
    "task",
    ["open Calc 3", "Click on the Calc 3 folder in Notes", "Can you open up my Calc 3 folder, please?", "go to Calc 3"],
)
def test_a_task_that_only_selects(task):
    assert only_selects(task, "Calc 3", "Notes")


@pytest.mark.parametrize(
    "task",
    ["open Calc 3 and make a note", "rename Calc 3", "delete the Calc 3 folder", "open the newest note in Calc 3"]
    + ["open Calc 2", "what is in Calc 3?", "open Calc 3 then Chem Lab"],
)
def test_a_task_that_asks_for_more(task):
    assert not only_selects(task, "Calc 3", "Notes")


def test_a_number_in_a_name_is_not_a_count():
    assert not ASKS_STEPS.search("open the Calc 3 folder") and not ASKS_STEPS.search("click ECE2K1")
    for task in ("set guests to 4", "press plus 3 more", "turn it up", "+3", "volume 40%"):
        assert ASKS_STEPS.search(task), task


def run(script, task, monkeypatch, selects=True, shows=True):
    """Notes: the folder is selected by the first click, and says so if `selects`."""
    as_brain_host(monkeypatch, "macos")
    brain, provider, _, _ = _live(script, early_done_threshold=None, verify_done=False, platform="macos")
    provider.looks_closer = True
    brain.ring.push(Frame(shot(window=True), W, H, 0.0, display=DISPLAY))
    execute, clicked = brain.executor.execute, []

    async def then(cmd, frame):
        res = await execute(cmd, frame)
        if cmd.verb == "click":
            clicked.append(cmd)
            if shows:
                picture = shot(window=True, row=YELLOW)
                brain.ring.push(Frame(picture, W, H, brain.clock.now() + 0.001, display=DISPLAY))
        return res

    async def controls(_frame):
        return folders(selects and bool(clicked))

    async def nothing_better(*_):
        return None

    brain.executor.execute, brain.controls = then, controls
    monkeypatch.setattr("qwenfall.brain.loop.look_closer", nothing_better)
    result = asyncio.run(brain.run(task))
    return result, [c["messages"][1].content for c in provider.calls], len(clicked)


AGAIN = CLICK + "wait 500\n"


def test_opening_one_folder_ends_with_the_click(monkeypatch):
    result, told, clicks = run([AGAIN] * 6, "open the Calc 3 folder", monkeypatch)
    assert (result.status, clicks, len(told)) == ("done", 1, 1) and "Calc 3" in result.summary


def test_a_selected_folder_is_never_clicked_again(monkeypatch):
    result, told, clicks = run([AGAIN] * 6, "find my homework in Calc 3", monkeypatch)
    assert clicks == 1 and result.status == "unverified" and len(told) == 3
    assert 'the app says "Calc 3" is selected now' in told[1]


def test_the_rest_of_a_longer_task_goes_on(monkeypatch):
    script = [AGAIN, "press cmd+n\n", 'done "ok"\n']
    result, _, clicks = run(script, "open Calc 3 and make a note", monkeypatch)
    assert result.status == "done" and clicks == 1 and result.turns == 3


def test_an_app_that_says_nothing_is_judged_by_the_pictures(monkeypatch):
    _, told, clicks = run([AGAIN, AGAIN, 'done "ok"\n'], "open the Calc 3 folder", monkeypatch, selects=False)
    assert clicks == 1 and "ot clicked again" in told[2]


def test_a_click_in_one_reply_three_times_runs_once(monkeypatch):
    _, _, clicks = run([AGAIN * 3, 'done "ok"\n'], "open the Calc 3 folder", monkeypatch, selects=False)
    assert clicks == 1


def test_the_model_is_told_when_nothing_happened(monkeypatch):
    _, told, _ = run([CLICK, 'done "ok"\n'], "open the Calc 3 folder", monkeypatch, selects=False, shows=False)
    assert "No visible screen change after click 464 309" in told[1]


@pytest.mark.parametrize(("task", "told"), [("what is this?", (640, 415)), ("open the Calc 3 folder", None)])
def test_where_the_user_points_is_said_when_it_matters(task, told):
    """The pictures do not show the pointer."""
    from types import SimpleNamespace

    from qwenfall.server.dispatch import SessionBrain

    session = SimpleNamespace(pointer_px=lambda _frame: (640, 415))
    brain = SimpleNamespace(_ran=[], _turn_no=1, task=task, executor=SimpleNamespace(s=session))
    assert SessionBrain._cursor_px(brain, None) == told
    brain._ran = ["click"]
    assert SessionBrain._cursor_px(brain, None) is None
