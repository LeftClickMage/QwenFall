"""21 December, a calculus practice exam: questions 5 and 6 were solved
right (A), but the click for A went to the question text, which starts with
the word "A"; nothing was selected, and the 4B said A was."""

import asyncio
from io import BytesIO

import pytest
from PIL import Image, ImageDraw

from qwenfall.brain import exam as ex
from qwenfall.brain import steps
from qwenfall.types import Frame
from test_dec20_evening import Page, button

BALLOON = (
    "A spherical balloon is inflating at a rate of 3 cubic inches per second. How fast, in inches per second, "
    "is the radius of the balloon increasing when the radius is 10 inches. The volume"
)
LADDER = "A 10-foot ladder is leaning against a wall when it begins to slip. How fast is the top sliding down?"


@pytest.mark.parametrize(
    ("name", "letter", "sentence"),
    [
        (BALLOON, "A", True),
        (LADDER, "A", True),
        ("A ball is thrown up. How high does it go?", "A", True),
        ("A 3/(400π)", "A", False),
        ("A y = 4x + 5", "A", False),
        ("A none of the above", "A", False),
        ("A f(x) is increasing on (4, ∞)", "A", False),
        ("A. The ladder slides away from the wall at three feet every second, faster and faster", "A", False),
        ("I only", "I", False),
        ("I think the answer is the one that you get when you take the derivative", "I", True),
    ],
)
def test_a_sentence(name, letter, sentence):
    assert ex.a_sentence(name, letter) is sentence


def test_the_question_text_is_not_choice_a():
    page = Page(
        "Go through this exam",
        controls=[
            dict(role="AXStaticText", value=BALLOON, x=74, y=320, w=1300, h=60, enabled=True),
            button("A 3/(400π)", 60, 500, 1500, 120),
            button("B 3/(40π)", 60, 650, 1500, 120),
        ],
    )
    e = ex.Exam(12, True, number=5, letter="A", stage="choose")
    assert asyncio.run(page._choice_control(e, page.frame)) == (100, 560)


def shot(w=1600, h=1000, circle_at=None) -> Frame:
    im = Image.new("RGB", (w, h), (28, 28, 28))
    d = ImageDraw.Draw(im)
    d.text((40, 300), "A spherical balloon is inflating", fill=(230, 230, 230))
    for y in (500, 650, 800):
        d.rectangle((30, y - 60, 1570, y + 60), outline=(90, 90, 90), width=2)
        d.ellipse((60, y - 45, 150, y + 45), outline=(170, 170, 170), width=5)
    if circle_at:
        d.ellipse((60, circle_at - 45, 150, circle_at + 45), fill=(214, 192, 143))
    b = BytesIO()
    im.save(b, "JPEG", quality=85)
    return Frame(b.getvalue(), w, h, 1.0, seq=1)


def exam_page() -> Page:
    page = Page("Go through this exam")

    async def wait_for(_until, seconds):
        await asyncio.sleep(min(seconds, 0.2))  # no new frame comes

    page.ring.wait_for = wait_for
    return page


def test_a_filled_circle_is_a_change_near_its_row_only():
    before, after = shot(), shot(circle_at=500)
    assert ex.changed_near(before, after, 500)
    assert not ex.changed_near(before, shot(), 500)  # the same screen, saved again
    assert not ex.changed_near(before, after, 300)  # the question text: a row away
    assert not ex.changed_near(before, after, 800)


def test_a_click_that_changed_nothing_is_tried_again_without_asking_the_4b(monkeypatch):
    asked = []

    async def picked(_provider, _frame):
        asked.append(1)
        return "A"  # what the 4B said on 21 December

    async def find(_eyes, what, _frame):
        return (105, 500) if "circle" in what else None

    monkeypatch.setattr(ex, "picked", picked)
    monkeypatch.setattr(steps, "find", find)
    page = exam_page()
    page.frame = shot()  # nothing selected after the click
    e = ex.Exam(12, True, number=5, letter="A", text="3/(400π)", stage="choose", tries=1, clicked=(shot(), 114, 330))
    line = asyncio.run(page._exam_choose(e, page.frame))
    assert asked == [] and line.startswith("click ") and "choice A" in line and e.stage == "choose"
    assert any(a == ("exam_click_no_change",) for a, _ in page.events)


def test_a_click_that_filled_the_circle_asks_the_4b_which_one(monkeypatch):
    async def picked(_provider, _frame):
        return "A"

    monkeypatch.setattr(ex, "picked", picked)
    page = exam_page()
    page.frame = shot(circle_at=500)
    e = ex.Exam(12, True, number=5, letter="A", stage="choose", tries=1, clicked=(shot(), 105, 500))
    assert asyncio.run(page._exam_choose(e, page.frame)) is None and e.stage == "submit"


def test_a_choice_selected_before_passes_on_the_second_click(monkeypatch):
    """Clicking a choice that was selected already changes nothing: the 4B decides then."""

    async def picked(_provider, _frame):
        return "A"

    monkeypatch.setattr(ex, "picked", picked)
    page = exam_page()
    page.frame = shot(circle_at=500)
    e = ex.Exam(12, True, number=5, letter="A", stage="choose", tries=2, clicked=(shot(circle_at=500), 105, 500))
    assert asyncio.run(page._exam_choose(e, page.frame)) is None and e.stage == "submit"


# Question 7: the right choice (E) was below the screen ----------------------
def solving_page(monkeypatch, controls):
    solved = []

    async def solve(_model, shots, _seconds, _tokens, text=""):
        solved.append(len(shots))
        return ("E", "(-1, 2), (3, 5)", "two peaks")

    monkeypatch.setattr(ex, "solve_choice", solve)
    page = exam_page()
    page.solver, page.shown = None, controls
    return page, solved


CHOICES = [
    button(f"{c} choice", 60, 400 + 150 * i, 1300, 120) for i, c in enumerate("ABC")
]  # D would start at 850 of 900


def test_no_submit_on_the_screen_scrolls_before_solving(monkeypatch):
    page, solved = solving_page(monkeypatch, CHOICES)
    e = ex.Exam(12, True, number=7)
    line = asyncio.run(page._exam_read(e, page.frame))
    assert line.startswith("scroll") and solved == [] and e.scrolled == steps.READ_SCROLL
    page.shown = [*CHOICES[1:], button("E choice", 60, 700, 1300, 120), button("Submit", 1300, 800)]
    assert (
        asyncio.run(page._exam_read(e, page.frame)) == "scroll 500 550 0 -800"
    )  # the question is seen again before the click
    assert solved == [2] and e.letter == "E" and e.scrolled == 0  # both screens


def test_submit_on_the_screen_solves_at_once(monkeypatch):
    page, solved = solving_page(monkeypatch, [*CHOICES, button("Submit", 1300, 800)])
    e = ex.Exam(12, True, number=7)
    assert asyncio.run(page._exam_read(e, page.frame)) is None and solved == [1]


def test_it_scrolls_twice_at_most(monkeypatch):
    page, solved = solving_page(monkeypatch, CHOICES)  # Submit never shows
    e = ex.Exam(12, True, number=7)
    lines = [asyncio.run(page._exam_read(e, page.frame)) for _ in range(3)]
    assert lines[:2] == ["scroll 500 550 0 800"] * 2 and solved == [3]
    assert lines[2] == "scroll 500 550 0 -1600" and (e.stage, e.scrolled) == (
        "choose",
        0,
    )  # E is not here: from the top again


@pytest.mark.parametrize("controls", [[], None])
def test_without_the_apps_controls_it_solves_as_before(monkeypatch, controls):
    page, solved = solving_page(monkeypatch, controls)
    e = ex.Exam(12, True, number=7)
    assert asyncio.run(page._exam_read(e, page.frame)) is None and solved == [1]


def test_not_asked_to_submit_it_solves_as_before(monkeypatch):
    page, solved = solving_page(monkeypatch, CHOICES)
    e = ex.Exam(12, False, number=7)
    assert asyncio.run(page._exam_read(e, page.frame)) is None and solved == [1]


# 21 December, 22:01: all the choices were there, and it scrolled for Submit ---
def below(controls, texts=None):
    page = exam_page()
    page.shown = controls
    if texts is not None:

        async def page_text():
            return texts, []

        page.page_text = page_text
    return asyncio.run(page._goes_on_below(None, page.frame))


def rows(letters, top=300, step=90):
    return [button(f"{c} {i} units", 60, top + step * i, 1300, 60) for i, c in enumerate(letters)]


def test_all_the_choices_are_there_and_only_submit_is_not():
    assert below(rows("ABCDEF", step=100)) is True  # no room to see whether there is a G
    assert below(rows("ABCDEF", step=100), ["What is it?", "A 0", "B 1", "C 2", "D 3", "E 4", "F 5"]) is False
    assert below(rows("ABC")) is False  # room for a D, and none there
    assert below(rows("ABCD"), ["A 0", "B 1", "C 2", "D 3", "E 4"]) is True  # E is below
    assert below([*rows("ABC"), button("Submit", 1300, 800)]) is False


def test_the_last_choice_in_the_text():
    assert ex.last_choice(["Q", "A 1", "B 2", "C 3"], steps._CHOICE) == "C"
    assert ex.last_choice(["B 2", "C 3"], steps._CHOICE) == "" == ex.last_choice([LADDER], steps._CHOICE)


def test_a_choice_behind_the_browsers_bar_is_not_clicked():
    page = Page("Go through this exam", controls=[button("A 1", 60, 40, 1300, 50), button("B 2", 60, 400, 1300, 50)])
    assert set(asyncio.run(page._choices_shown(ex.Exam(12, True, number=5), page.frame))) == {"B"}


def test_gemin_is_gemini():
    assert ex.CHATS["gemin"] == ex.CHATS["gemeni"] == "Gemini"
