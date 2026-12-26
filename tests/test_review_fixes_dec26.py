"""26 December, a review of the day's changes: black pictures were never chosen, the button "Unwatched" was looked for once, the title
of a wrong video was waited for to the end, and a list of vitamins passed for a formula."""

import asyncio
from io import BytesIO
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from qwenfall.brain.sources import really_there
from qwenfall.types import Frame
from test_not_watched_dec25 import CHIP, hunts, picture

W, H = 1568, 1018


def blank(n, faces, seq=1):
    """`n` videos with nothing in the place of their pictures but one colour."""
    img = Image.open(BytesIO(picture([0] * n, step=233)[0].jpeg))
    for i in range(n):
        ImageDraw.Draw(img).rectangle((260, 150 + 233 * i, 660, 375 + 233 * i), fill=faces)
    out = BytesIO()
    img.save(out, "JPEG", quality=80)
    return Frame(out.getvalue(), W, H, 1.0, seq=seq)


def timed(monkeypatch, brain):
    """The clock goes on by the waits only."""
    now = [0.0]

    async def sleep(s):
        now[0] += s

    async def wait_for(_until, s):
        now[0] += s

    monkeypatch.setattr("qwenfall.brain.loop.asyncio.sleep", sleep)
    monkeypatch.setattr("qwenfall.brain.loop.time", SimpleNamespace(monotonic=lambda: now[0], time=lambda: now[0]))
    brain.ring.wait_for = wait_for
    return now


@pytest.mark.parametrize("faces", [(0, 0, 0), (15, 15, 15)])
def test_a_black_picture_is_chosen_at_the_second_look(monkeypatch, faces):
    brain, hunt = hunts(monkeypatch, [0] * 3, step=233)
    frame = blank(3, faces)
    brain.ring.newest = lambda: frame
    now = timed(monkeypatch, brain)
    assert asyncio.run(brain._next_screen(hunt)).startswith("scroll ") and now[0] > 2.0
    began = now[0]
    assert asyncio.run(brain._next_screen(hunt)).startswith("click ") and brain._sought == "Video number 1"
    assert now[0] - began > 2.0  # its picture had that time to come


def test_a_picture_that_comes_late_is_looked_at(monkeypatch):
    """Empty at the first look, watched at the second: not chosen for having been empty."""
    brain, hunt = hunts(monkeypatch, [1, 1, 1], step=233)
    full, frames = brain.ring.newest(), [blank(3, (15, 15, 15))]
    brain.ring.newest = lambda: frames[0]
    timed(monkeypatch, brain)
    assert asyncio.run(brain._next_screen(hunt)).startswith("scroll ")
    frames[0] = full
    assert not asyncio.run(brain._next_screen(hunt)).startswith("click ")
    assert not brain._blank


def with_button(brain, shown_from=1, after=None):
    """The page with "Unwatched" from that look on; `after`: what its list and button are once it was pressed."""
    shown, looks = asyncio.run(brain._controls_now(None)), [0]

    async def now(_frame):
        looks[0] += 1
        if after and brain._chip:
            return [{**CHIP, "value": after}, *shown]
        return [CHIP, *shown] if looks[0] >= shown_from else shown

    brain._controls_now = now
    return looks


@pytest.mark.parametrize("look", [1, 2, 3])
def test_the_button_may_come_after_the_titles(monkeypatch, look):
    brain, hunt = hunts(monkeypatch, [1, 1, 1])
    with_button(brain, look)
    assert asyncio.run(brain._next_screen(hunt)).endswith('"Unwatched"')


def test_without_the_button_it_is_not_looked_for_again(monkeypatch):
    brain, _ = hunts(monkeypatch, [1, 1, 1])
    looks = with_button(brain, 99)
    assert [asyncio.run(brain._only_unwatched()) for _ in range(3)] == [""] * 3 and looks[0] == 3


def test_a_list_that_the_button_leaves_as_it_was(monkeypatch):
    brain, _ = hunts(monkeypatch, [0, 0, 0])
    with_button(brain, after="1")
    now = timed(monkeypatch, brain)
    assert asyncio.run(brain._only_unwatched()).endswith('"Unwatched"')
    assert asyncio.run(brain._only_unwatched()) == "" and 1.0 <= now[0] < 2.0


def test_a_button_that_is_not_on_yet_is_waited_for(monkeypatch):
    brain, _ = hunts(monkeypatch, [0, 0, 0])
    with_button(brain, after="0")
    now = timed(monkeypatch, brain)
    asyncio.run(brain._only_unwatched())
    assert asyncio.run(brain._only_unwatched()) == "" and now[0] >= 5.0


def titles(monkeypatch, *said):
    """What the window is called, look by look; the last one stays."""
    brain, hunt = hunts(monkeypatch, [0])
    now, names, read = timed(monkeypatch, brain), list(said), []

    async def controls(_frame):
        read.append(1)
        return []

    async def by_picture(*_a):
        return "read from the picture"

    brain._controls_now = controls
    brain.app_title = lambda: names[min(len(read), len(names)) - 1]
    monkeypatch.setattr("qwenfall.brain.loop.open_title", by_picture)
    return brain, hunt, now


def test_the_steady_title_of_another_video(monkeypatch):
    brain, _, now = titles(monkeypatch, "(3) Another video entirely - YouTube")
    assert asyncio.run(brain._title_now("Frogs of the Amazon")) == "read from the picture" and now[0] < 1.5


@pytest.mark.parametrize("known", [True, False])
def test_the_name_of_the_results_is_sat_out(monkeypatch, known):
    """Zen keeps it for 2 to 3 seconds after the click."""
    brain, hunt, now = titles(monkeypatch)
    results = "(3) what I looked at - YouTube \u2014 Zen" if known else f"(3) {hunt.name} - YouTube \u2014 Zen"
    names = [results] * 8 + ["(3) Frogs of the Amazon - YouTube \u2014 Zen"]
    looks = [0]

    async def controls(_frame):
        looks[0] += 1
        return []

    brain._controls_now, brain.app_title = controls, lambda: names[min(looks[0], len(names)) - 1]
    if known:
        asyncio.run(brain._watch_links(brain.ring.newest()))
        looks[0] = 0
    assert asyncio.run(brain._title_now("Frogs of the Amazon")) == "Frogs of the Amazon" and now[0] > 2.5


@pytest.mark.parametrize(
    ("line", "kept"),
    [
        ("Vitamins A, B, C, D and E are found in most fresh vegetables.", True),
        ("Hepatitis A, B, C, D and E are caused by different viruses.", True),
        ("We won 3 0 on Friday against the best team there is.", True),
        ("Every child learns early that 2 + 2 = 4 in school.", True),
        ("The energy is E = m c 2 in every textbook of physics.", False),
        ("In a right triangle the sides obey a 2 + b 2 = c 2.", False),
        ("The area of the circle is A r e a when it is drawn.", False),
    ],
)
def test_a_list_of_letters_is_no_formula(line, kept):
    assert really_there(line, [line]) == [line] * kept
