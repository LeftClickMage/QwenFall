"""25 December, 20:58: "Find me a YouTube video about the Fly Cam Vista 2 and Fly Cam Zest Pro that I have not watched yet."
"not" at the end hid what it asks for: the model opened YouTube and typed without a click. Now it is the usual search, and
what has YouTube's red bar at the foot of its picture, or was played by Tantis, is passed over."""

import asyncio
from io import BytesIO
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from tantis import reword
from tantis.brain import unwatched
from tantis.brain.unwatched import told_apart, was_played, without_the_wish
from tantis.brain.videos import hunt_for
from tantis.server.session import Session
from tantis.types import Frame
from test_youtube_dec21 import hunting

SAID = "Find me a YouTube video about the Fly Cam Vista 2 and Fly Cam Zest Pro that I have not watched yet."


@pytest.mark.parametrize(
    ("said", "plain"),
    [
        (SAID, "Find me a YouTube video about the Fly Cam Vista 2 and Fly Cam Zest Pro."),
        ("find me a youtube video about frogs that i haven't seen before", "find me a youtube video about frogs"),
        ("Play a video about black holes I've never watched", "Play a video about black holes"),
        ("Play an unwatched video about sourdough", "Play a video about sourdough"),
        ("Pull up a MrBeast video that I haven't watched yet please", "Pull up a MrBeast video please"),
        ("Find me a video on rowing, one I have not seen", "Find me a video on rowing"),
        ("Find me a video about chess that I didn't watch already", "Find me a video about chess"),
        ("Show me a YouTube video about Rome that's new to me", "Show me a YouTube video about Rome"),
        ("Find a YouTube video about Rome, but not one I've already watched", "Find a YouTube video about Rome"),
        ("Play the latest Tom Scott video I have not watched yet", "Play the latest Tom Scott video"),
        ("Find me a video about knots that hasn\u2019t been watched yet", "Find me a video about knots"),
    ],
)
def test_the_wish_is_taken_off(said, plain):
    assert without_the_wish(said).lower().strip(".") == plain.lower().strip(".").removesuffix(" please")
    assert reword.read_by_a_rule(said)


@pytest.mark.parametrize("said", ["Find me a YouTube video about frogs", "Have I watched this video?", "I have not watched this video yet", "Find a video about people who have never seen snow", "Write a note that says I have not watched it yet", "Tell me about films I have not seen", "Don't play the video"])
def test_no_such_wish(said):
    assert without_the_wish(said) == ""


W, H = 1568, 1018


def picture(bars, page=(15, 15, 15), top=150, step=250, grid=False, faces=(90, 140, 60)):
    """YouTube's results as it draws them: a picture with round corners, a red bar at its foot as far as it was watched."""
    img = Image.new("RGB", (W, H), page)
    d, links = ImageDraw.Draw(img), []
    for i, share in enumerate(bars):
        x, y = (260 + 430 * (i % 3), top + 330 * (i // 3)) if grid else (260, top + step * i)
        w, h = (400, 225)
        d.rounded_rectangle((x, y, x + w, y + h), 10, fill=faces)
        d.rectangle((x + 40, y + 60, x + 260, y + 90), fill=(240, 20, 30))  # red in the picture is no bar
        d.rectangle((x, y + 150, x + w, y + 153), fill=(240, 20, 30))
        if share:
            for n in range(round(w * share)):
                d.line((x + n, y + h - 3, x + n, y + h), fill=(234, 51 + n // 34, 61 + n // 6))
            for cx, cy in ((x, y + h), (x + 1, y + h), (x, y + h - 1)):
                img.putpixel((cx, cy), page)
        at = (x, y + h + 12) if grid else (x + w + 14, y + 2)
        links.append((f"Video number {i + 1}", dict(role="AXLink", title=f"Video number {i + 1} 12 minutes, 4 seconds", x=at[0], y=at[1], w=360, h=44, enabled=True)))
    out = BytesIO()
    img.save(out, "JPEG", quality=70)
    return Frame(out.getvalue(), W, H, 1.0, seq=1), links


@pytest.mark.parametrize("page", [(15, 15, 15), (255, 255, 255)])
def test_the_red_bar_in_a_list(page):
    frame, links = picture([1, 0, 0.1, 0], page)
    assert told_apart(frame, links) == {0: True, 1: False, 2: True, 3: None}  # the foot of the last is not on the screen


@pytest.mark.parametrize("page", [(15, 15, 15), (255, 255, 255)])
def test_the_red_bar_in_a_grid(page):
    frame, links = picture([0, 0.5, 0, 1, 0, 0], page, grid=True)
    assert told_apart(frame, links) == {0: False, 1: True, 2: False, 3: True, 4: False, 5: False}


def test_a_red_picture_has_no_bar():
    frame, links = picture([0, 0, 0], faces=(230, 30, 40))
    assert told_apart(frame, links) == dict.fromkeys(range(3), False)


def test_what_was_played():
    played = ["Flycam Zest Pro - Best Stabilizer | Review (329K views)", "Frogs"]
    assert was_played("Flycam Zest Pro \u2013 Best Stabilizer | Review", played) and was_played("Frogs", played)
    assert not was_played("Frogs of the Amazon", played) and not was_played("Fly", played) and not was_played("Flycam Vista", played)


def hunts(monkeypatch, bars, played=(), task=SAID, **kw):
    frame, links = picture(bars, **kw)
    brain = hunting(monkeypatch, [el for _, el in links], None)
    brain.ring = SimpleNamespace(newest=lambda: frame, changes=1)
    brain.task, brain._unwatched, brain.played = without_the_wish(task), True, list(played)
    hunt = brain._hunt = hunt_for(brain.task) or unwatched_hunt()
    hunt.stage, hunt.plays = "list", True

    async def quick(_s):
        return None

    monkeypatch.setattr("tantis.brain.loop.asyncio.sleep", quick)
    return brain, hunt


def unwatched_hunt():
    from tantis.brain.videos import Age, Hunt

    return Hunt("Fly Cam Vista 2 and Fly Cam Zest Pro", Age(0, "any"), True)


def test_the_first_that_was_not_watched_is_played(monkeypatch):
    brain, hunt = hunts(monkeypatch, [1, 0.3, 0, 0], step=233)
    assert asyncio.run(brain._next_screen(hunt)).startswith("click ") and brain._sought == "Video number 3" and hunt.stage == "clicked"


def test_what_it_played_itself_is_passed_over(monkeypatch):
    brain, hunt = hunts(monkeypatch, [0, 0, 0], ["Video number 1"])
    asyncio.run(brain._next_screen(hunt))
    assert brain._sought == "Video number 2"


def test_further_down_when_all_were_watched_and_an_end(monkeypatch):
    brain, hunt = hunts(monkeypatch, [1, 1, 1])
    lines = [asyncio.run(brain._next_screen(hunt)) for _ in range(3)]
    assert lines[:2] == ["scroll 500 500 0 600"] * 2 and lines[2].startswith("say ") and "not watched" in lines[2]
    assert hunt.stage == "over" and not brain._sought


def test_without_the_wish_the_first_one_is_played(monkeypatch):
    brain, hunt = hunts(monkeypatch, [1, 0, 0])
    brain._unwatched = False
    asyncio.run(brain._next_screen(hunt))
    assert brain._sought == "Video number 1"


def test_the_session_keeps_what_it_played_only_with_memory_on():
    s = SimpleNamespace(memory="on", played=[], _history=[], history=[], clock=SimpleNamespace(now=lambda: 0), mode="drive", user_tasks=set(), last_answer=None, answers=[], read_on=())
    t = SimpleNamespace(title="x", id=1)
    for said in ("Playing: Frogs of the Amazon", "Playing the first video", "Opened the page"):
        Session.remember(s, t, said)
    assert s.played == ["Frogs of the Amazon"]
    s.memory = ""
    Session.remember(s, t, "Playing: Toads")
    assert s.played == []


def test_the_brain_takes_the_wish_off_before_it_begins(monkeypatch):
    import brain_host
    from test_brain import make

    brain_host.as_brain_host(monkeypatch, "macos")
    brain, provider, _, _ = make(['done "x"'], platform="macos")
    provider.brief = True
    asyncio.run(brain.run(SAID))
    assert brain._unwatched and "not watched" not in brain.task
    assert unwatched.without_the_wish(brain.task) == ""


def test_a_bar_of_a_few_seconds():
    """26 December, the real page: 40 seconds of 21 minutes were watched."""
    frame, links = picture([0.022, 0, 0])
    assert told_apart(frame, links) == {0: True, 1: False, 2: False}


def test_a_picture_that_is_still_to_come(monkeypatch):
    frame, links = picture([0, 0, 0], faces=(15, 15, 15))
    img = Image.open(BytesIO(frame.jpeg))
    ImageDraw.Draw(img).rectangle((260, 150, 1000, 890), fill=(15, 15, 15))
    out = BytesIO()
    img.save(out, "JPEG")
    assert unwatched.still_empty(Frame(out.getvalue(), W, H, 1.0, seq=2), links) == {0, 1, 2}
    assert unwatched.still_empty(picture([0, 1, 0])[0], links) == set()


CHIP = dict(role="AXRadioButton", title="Unwatched", value="0", x=448, y=90, w=83, h=29, enabled=True)


def test_youtubes_own_button_is_pressed_first_and_once(monkeypatch):
    brain, hunt = hunts(monkeypatch, [1, 0, 0])
    shown = asyncio.run(brain._controls_now(None))

    async def now(_frame):
        return [CHIP, *shown]

    brain._controls_now = now
    assert asyncio.run(brain._next_screen(hunt)).endswith('"Unwatched"') and hunt.stage == "list"
    shown = shown[1:]  # the list without the first
    assert asyncio.run(brain._next_screen(hunt)).startswith("click ") and hunt.stage == "clicked" and brain._placed


def test_the_button_is_left_alone_without_the_wish(monkeypatch):
    brain, hunt = hunts(monkeypatch, [1, 0, 0])
    shown = asyncio.run(brain._controls_now(None))

    async def now(_frame):
        return [CHIP, *shown]

    brain._controls_now, brain._unwatched = now, False
    asyncio.run(brain._next_screen(hunt))
    assert brain._sought == "Video number 1"
