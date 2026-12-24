"""23 December: the 4B copied "blue" as "red" from a screenshot, while the page had the question word for word."""

import asyncio
import json
from pathlib import Path

import pytest

from qwenfall.brain import exam as ex

AREA = (200, 100, 1200, 1100)
PAGES = json.loads((Path(__file__).parent / "data" / "boilerexams_controls.json").read_text())


def el(said, x, y, w=0, h=24, role="AXStaticText"):
    return dict(role=role, x=x, y=y, w=w or 8 * len(said), h=h, enabled=True, **{"value" if role == "AXStaticText" else "title": said})


def page(stem=("A box holds 5 red and 3 blue marbles. What is the chance that it is blue?",), choices=("3/8", "3/5", "5/8"), extra=()):
    out = [el("Previous question", 210, 120, role="AXButton"), el("Question 3", 250, 180, h=30), el("Practice Exam 1", 250, 214, role="AXLink"), el("Practice Exam 1", 250, 214)]
    y = 250
    for line in stem:
        out.append(el(line, 250, y))
        y += 40
    y += 20
    for i, c in enumerate(choices):
        out += [el(f"{chr(65 + i)} {c}", 240, y - 20, 900, 70, role="AXRadioButton"), el(chr(65 + i), 260, y, 12), el(c, 320, y)]
        y += 90
    return [*out, el("Submit", 900, y, role="AXButton"), *extra]


def test_the_pages_own_words():
    assert ex.plain_question(page(), AREA) == "A box holds 5 red and 3 blue marbles. What is the chance that it is blue? A) 3/8 B) 3/5 C) 5/8"
    two = ex.plain_question(page(stem=("Read this first.", 'Which word means "big"?'), choices=("small", "large", "a", "late in the day")), AREA)
    assert two == 'Read this first. Which word means "big"? A) small B) large C) a D) late in the day'


def test_a_long_text_is_taken_whole():
    long = "A lab measures the same rod four times. " * 6 + "What is the mean?"
    cut = page(stem=(long[:120],))
    assert ex.plain_question(cut, AREA) == ""  # the rest is not known
    assert ex.plain_question(cut, AREA, ["Question 3", long]).startswith(long + " A) 3/8")
    assert ex.plain_question(cut, AREA, [long, long[:120] + " other"]) == ""  # which of the two is it?


@pytest.mark.parametrize("controls", [
    page(stem=("Find the value of",)),  # a formula is drawn after it
    page(stem=("Find the limit of", "as x goes to 2.")),
    page(stem=("Compute the derivative of f(x) = x",), extra=[el("2", 540, 246, 8, 12), el(".", 550, 250, 5)]),  # a power by itself
    page(extra=[el("", 260, 262, 300, 200, role="AXImage")]),
    page(stem=("Which graph shows a line?",)),
    page(stem=("The region is shown below. What is its area?",)),
    page(extra=[el("Question 4", 250, 700, h=30)]),  # two questions
    page(choices=("3/8",)),
    page(choices=("3/8", "", "5/8")),  # a choice that is a picture
    page()[4:],  # its heading is off the screen
    [],
])  # fmt: skip
def test_anything_else_is_copied_from_the_screenshot(controls):
    assert ex.plain_question([e for e in controls if e["w"]], AREA) == ""


def test_a_gap_above_the_choices_is_a_formula():
    p = page()
    for e in p:
        if e["y"] > 280:
            e["y"] += 80
    assert ex.plain_question(p, AREA) == ""


def safari(choices, extra=()):
    """Safari lists the button of a choice, and nothing in it."""
    names = [f"{chr(65 + i)} {c}" for i, c in enumerate(choices)]
    return [e for e in page(choices=choices, extra=extra) if e["role"] != "AXStaticText" or e["y"] < 300 and e["x"] == 250] if names else []


@pytest.mark.parametrize("choices, sure", [
    (("3/8", "3/5", "5/8"), True), (("42 dollars", "45 dollars"), True), (("4", "5", "10"), True), (("a small house", "Mercury"), True),
    (("23", "32"), False),  # 2^3 and 3^2?
    (("1 3", "2 3"), False), (("x2", "x3"), False), (("103 m", "104 m"), False), (("− sin \u2061 t", "cos t"), False),
])  # fmt: skip
def test_the_choices_by_the_names_of_their_buttons(choices, sure):
    text = ex.plain_question(safari(choices), AREA)
    assert text.endswith(f"A) {choices[0]} B) {' '.join([choices[1], *(f'{chr(67 + i)}) {c}' for i, c in enumerate(choices[2:]))])}") if sure else text == ""


@pytest.mark.parametrize("name", ["q3", "q5"])
def test_maths_in_pieces_is_not_plain(name):
    assert ex.plain_question(PAGES[name], (0, 0, 900, 4000)) == ""


def test_the_solver_gets_the_words_and_no_picture():
    asked = []

    class Solver:
        describes = True

        async def text_of(self, shots):
            raise AssertionError("no picture is read")

        async def stream(self, messages, *, images=(), max_tokens=0):
            asked.append((messages[-1].content, images))
            yield "WHY: 3 of 8.\nCHOICE: A\nTEXT: 3/8"

    assert asyncio.run(ex.solve_choice(Solver(), ["a picture"], 5, 100, "A box ... A) 3/8 B) 3/5"))[:2] == ("A", "3/8")
    assert "A box ... A) 3/8" in asked[0][0] and not asked[0][1]


def test_the_tabs_in_the_sidebar_of_zen_are_not_the_question():
    """23 December: with the sidebar shown, all five questions were copied from pictures, at 6 to 16 s each."""
    said = [str(e["value"]) for e in page() if e["role"] == "AXStaticText"]
    area = (0, 100, 1400, 1100)
    tabs = [el("Google Gemini", 60, 236, 110, 16), el("127.0.0.1:8791", 60, 258, 110, 16), el("Another tab", 60, 300, 100, 16)]
    asked = ex.plain_question(page(), area)
    assert asked and ex.plain_question(page() + tabs, area) == ""  # not known whose words they are
    assert ex.plain_question(page() + tabs, area, said) == asked
    space = el("Space", 14, 112, 34, 14)  # the workspace's name above the tabs comes with the text of the window
    assert ex.plain_question([space, *page(), *tabs], area, ["Space", *said]) == asked
    among = el("Google Gemini", 400, 256, 110, 16)
    assert ex.plain_question([*page(), among], area, said) == ""  # between the page's words: a doubt
