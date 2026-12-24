"""The search for an old video reads the page's own text (23 December 2026): with a picture for each screen it ran
out of time on a channel that posts several videos a day."""

import asyncio

import pytest

from qwenfall.brain.videos import hunt_for
from qwenfall.brain.views import with_ages
from test_youtube_dec21 import hunting

TASK = "Find a MrBeast video that was posted at least one year ago"


def page(*ages, first=1, views="1.2M views"):
    """Three videos a row, as YouTube's Videos page lists them."""
    out = []
    for i, age in enumerate(ages):
        x, y = 100 + 480 * (i % 3), 300 + 330 * (i // 3)
        out += [
            dict(role="AXLink", title=f"Video number {first + i} 21 minutes, 4 seconds", x=x, y=y, w=400, h=44),
            dict(role="AXStaticText", value=views, x=x, y=y + 50, w=70, h=16),
            dict(role="AXStaticText", value=age, x=x + 90, y=y + 50, w=70, h=16),
        ]
    return out


def start(monkeypatch, controls, task=TASK):
    hunt = hunt_for(task)
    hunt.stage, hunt.sorted, hunt.known = "list", True, True
    brain = hunting(monkeypatch, controls, hunt)
    brain.task = task

    async def no_picture(*_a):
        raise AssertionError("the 4B was asked")

    monkeypatch.setattr("qwenfall.brain.loop.videos_on", no_picture)
    return brain, hunt


def test_each_video_with_its_own_age():
    controls = page("3 days ago", "1 month ago", "11 months ago", "Streamed 1 year ago", "2 years ago")
    links = [(c["title"], c) for c in controls if c["role"] == "AXLink"]
    assert [a for *_, a in with_ages(links, controls, 1018)] == [
        "3 days ago", "1 month ago", "11 months ago", "Streamed 1 year ago", "2 years ago",
    ]  # fmt: skip
    assert with_ages(links, [c for c in controls if "ago" not in str(c.get("value"))], 1018) == []


def test_the_first_that_old_without_a_model(monkeypatch):
    brain, hunt = start(monkeypatch, page("10 months ago", "11 months ago", "1 year ago", "1 year ago"))
    assert asyncio.run(brain._next_screen(hunt)) == 'done "Found it: Video number 3 (1 year ago)"'


def test_playing_it_clicks_its_title(monkeypatch):
    brain, hunt = start(monkeypatch, page("11 months ago", "1 year ago"), TASK.replace("Find", "Play"))
    line = asyncio.run(brain._next_screen(hunt))
    assert line == f"click {round(780 / 1.568)} {round(322 / 1.018)}" and brain._sought == "Video number 2"


def test_far_down_it_asks_for_the_oldest_first(monkeypatch):
    now = []
    brain, hunt = start(monkeypatch, now)
    lines = []
    for screen in range(6):
        now[:] = page(*["2 days ago"] * 6, first=1 + 6 * screen)
        lines.append(asyncio.run(brain._next_screen(hunt)))
    assert lines[:5] == ["scroll 500 500 0 1800"] * 5 and lines[5].startswith("scroll 500 500 0 -")
    assert hunt.stage == "order" and hunt.order == "Oldest"
    # With the oldest first, the first one is it.
    hunt.stage, hunt.sorted, hunt.ordered = "list", False, True
    now[:] = page("19 years ago", "19 years ago", "18 years ago", first=900)
    assert asyncio.run(brain._next_screen(hunt)) == 'done "Found it: Video number 900 (19 years ago)"'


@pytest.mark.parametrize("ages", [["2 months ago"] * 6, ["7 months ago"] * 6])
def test_near_enough_it_goes_on_down(monkeypatch, ages):
    now = []
    brain, hunt = start(monkeypatch, now, TASK if ages[0][0] == "7" else TASK.replace("one year", "three months"))
    for screen in range(7):
        now[:] = page(*ages, first=1 + 6 * screen)
        assert asyncio.run(brain._next_screen(hunt)).startswith("scroll 500 500 0 ")
        assert hunt.stage == "list"


def test_a_page_that_lists_nothing_goes_to_the_picture(monkeypatch):
    brain, hunt = start(monkeypatch, [])

    async def pictures(*_a):
        return [("Old one", "1y ago"), ("Older", "2y ago")]

    monkeypatch.setattr("qwenfall.brain.loop.videos_on", pictures)
    assert asyncio.run(brain._next_screen(hunt)) == 'done "Found it: Old one (1y ago)"' and not hunt.by_page


def opened(monkeypatch, addresses, title, seen="Another one"):
    brain = hunting(monkeypatch, [], None)
    brain.task, looks = TASK, []

    async def address():
        return addresses.pop(0) if len(addresses) > 1 else addresses[0]

    async def reads(*_a):
        looks.append(1)
        return seen

    monkeypatch.setattr(brain, "frontmost_app", lambda: "Safari")
    monkeypatch.setattr("qwenfall.brain.loop.open_title", reads)
    brain.page_address, brain.app_title = address, title and (lambda: title)
    return brain, looks


def test_the_address_and_the_title_say_which_video_opened(monkeypatch):
    channel, video = "https://www.youtube.com/@MrBeast/videos", "https://www.youtube.com/watch?v=abc"
    brain, looks = opened(monkeypatch, [channel, video], "(114) I Rode The Longest Train - YouTube — Little Zen")
    assert asyncio.run(brain._on_video_page())
    assert asyncio.run(brain._title_now("I Rode The Longest Train")) == "I Rode The Longest Train" and not looks
    # Another title than the one that was clicked: the picture decides, as the window may be a step behind.
    assert asyncio.run(brain._title_now("Something else entirely")) == "Another one" and looks
    for address in (channel, ""):
        assert not asyncio.run(opened(monkeypatch, [address], None)[0]._on_video_page())
    assert asyncio.run(opened(monkeypatch, [video], None)[0]._title_now("x")) == "Another one"


def test_it_waits_until_the_list_is_in_the_new_order(monkeypatch):
    """The list was read before YouTube had sorted it again, and the 4B took over (28 s)."""
    now = page("2 days ago", "3 days ago", "3 days ago")
    now.append(dict(role="AXButton", title="Oldest", x=300, y=200, w=70, h=32))
    brain, hunt = start(monkeypatch, now, "Play the oldest MrBeast video")
    assert hunt.order == "Oldest"
    hunt.stage, waits = "order", []
    brain._ran = [1]

    async def wait_for(*_a):
        waits.append(1)
        if len(waits) == 7:
            now[:-1] = page("14 years ago", "14 years ago", "13 years ago", first=70)

    brain.ring.wait_for = wait_for
    find = asyncio.run(brain._find_video(2))
    assert find == f"click {round(335 / 1.568)} {round(216 / 1.018)}" and hunt.stage == "ordered"
    assert asyncio.run(brain._find_video(3)).startswith("click ") and brain._sought == "Video number 70" and len(waits) >= 7
