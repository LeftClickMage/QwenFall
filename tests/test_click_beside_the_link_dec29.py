"""29 December, 00:04: "Can you find me a website selling an ARRI microfiber cloth?" The right row of the results was clicked
25 px after the end of its title, on nothing, and only the second click opened the shop."""

import asyncio

import pytest
from brain_host import as_brain_host
from test_brain import _live, _screen_moves_after_each_action
from test_small_models import DONE, Eyes

from tantis.brain.aim import aim, aim_in_row
from tantis.brain.lookup_asks import finds

W, H = 1568, 1018
NAME = "link to B&H Photo's ARRI Optical Cleaning Cloth page"


def el(title, x, y, w, h, role="AXLink", **more):
    return {"role": role, "title": title, "x": x, "y": y, "w": w, "h": h, **more}


SHOP = el("ARRI Optical Cleaning Cloth (14.6 X 17.7 B&H Photo https://www.bhphotovideo.com \u203a 1405174-REG", 254, 773, 348, 54)
OTHER = el("ARRI Optical Cleaning Cloth 14.6 x 17.7 inch Filmtools https://www.filmtools.com", 254, 907, 382, 54)
OVERVIEW = el("ARRI Optical Cleaning Cloth", 282, 418, 198, 18)
SMALL = el("About this result", 569, 778, 31, 22, "AXButton")
PAGE = [OVERVIEW, SHOP, SMALL, OTHER, el("ARRI Optical Cleaning Cloth (14.6 X 17.7", 254, 840, 646, 16, "AXStaticText")]


def test_the_click_goes_to_the_title_in_its_row():
    assert aim(NAME, 627, 813, PAGE, W, H) is None  # no control has exactly that name
    assert aim_in_row(NAME, 627, 813, PAGE, W, H) == (428, 813, SHOP)


def test_a_click_on_a_control_stays():
    assert aim_in_row(NAME, 423, 813, PAGE, W, H) is None
    assert aim_in_row(NAME, 580, 785, PAGE, W, H) is None


@pytest.mark.parametrize(
    "name, x, y",
    [
        (NAME, 700, 930),  # in the row of the other shop
        (NAME, 627, 875),  # between two results: neither is its row
        (NAME, 1300, 813),  # far to the side
        ("link to the Reddit thread", 627, 813),  # other words
        ("link", 627, 813),
        ("the B&H page", 627, 813),  # nothing left that tells links apart
        ("", 627, 813),
    ],
)
def test_nothing_is_guessed(name, x, y):
    assert aim_in_row(name, x, y, PAGE, W, H) is None


def test_another_number_is_another_thing():
    rows = [el("Lecture 4 slides", 100, 200, 150, 20)]
    assert aim_in_row("Lecture 3 slides link", 300, 210, rows, W, H) is None
    assert aim_in_row("Lecture 4 slides link", 300, 210, rows, W, H) == (175, 210, rows[0])


def test_what_is_typed_in_or_switched_off_is_no_target():
    field, off = el("Optical cleaning cloth", 100, 200, 150, 20, "AXTextField"), el("Optical cleaning cloth", 100, 200, 150, 20, enabled=False)
    assert aim_in_row("optical cleaning cloth", 300, 210, [field], W, H) is None and aim_in_row("optical cleaning cloth", 300, 210, [off], W, H) is None


def clicked(monkeypatch, controls, eyes="[400, 800]"):
    as_brain_host(monkeypatch, "macos")
    brain, _, _, _ = _live([f'click 100 100 "{NAME}"\n', DONE], early_done_threshold=None, verify_done=False, platform="macos")
    brain.eyes, brain.controls, brain.frontmost_app = Eyes(eyes), controls, lambda: "Zen"
    _screen_moves_after_each_action(brain)
    asyncio.run(brain.run("Can you find me a website selling an ARRI microfiber cloth?"))
    return [tuple(map(int, c.raw.split()[1:3])) for c in brain._ran if c.verb == "click"]


def test_a_whole_click_lands_on_the_link(monkeypatch):
    """In a frame of 1280 x 831 the click model says (512, 665)."""
    link = el(SHOP["title"], 200, 630, 290, 44)

    async def controls(_):
        return [link]

    assert clicked(monkeypatch, controls) == [(345, 665)]


def test_without_a_link_there_the_point_stands(monkeypatch):
    async def controls(_):
        return [el("Other thing", 200, 630, 290, 44)]

    assert clicked(monkeypatch, controls) == [(512, 665)]


@pytest.mark.parametrize("said, words", [("Can you find me a ARRI microfiber cloth?", "ARRI microfiber cloth"), ("find me an ARRI microfiber cloth", "ARRI microfiber cloth"), ("find me A Quiet Place showtimes", "A Quiet Place showtimes")])
def test_the_article_is_not_searched_for(said, words):
    assert finds(said) == ("web", words)
