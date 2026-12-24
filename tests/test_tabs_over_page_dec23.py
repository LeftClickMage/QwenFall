"""23 December, live in Zen: a quiz went wrong four ways at once. Compact mode's tabs lay over the page, so the choices
under them were passed over; the picture way found "choice A" on the window's yellow button, which minimized it; the
exam went on in the app behind it; and "Don't do the quiz" clicked Submit."""

import json
from pathlib import Path

import pytest

from qwenfall.audio.utterance import is_stop, only_forbids
from qwenfall.brain.pages import sends_unasked
from qwenfall.brain.sheet import browser_tabs, read_items, tabs_over_page

OVER = json.loads((Path(__file__).parent / "data" / "zen_tabs_over_page.json").read_text())
SIDEBAR = [el for el in OVER if el["x"] + el["w"] <= 214 and (el["y"] > 270 and el["y"] + el["h"] < 300 and el["h"] >= 28 or 170 <= el["y"] <= 275 and el["w"] >= 180 or el["y"] > 900)]
PAGE = [el for el in OVER if el["x"] >= 60 and el["y"] > 60 and el not in SIDEBAR and el["y"] < 600 and "pinned" not in str(el.get("value")) and "Gemini" not in str(el.get("value")) and "8791" not in str(el.get("value"))]


def test_the_tabs_lie_over_the_page():
    assert browser_tabs(OVER) > 190 and tabs_over_page(OVER) == browser_tabs(OVER)
    assert read_items(OVER, 1568, 1018) == []


def test_without_them_the_quiz_is_read():
    page = [el for el in PAGE if not (el.get("role") == "AXRadioButton" and el["w"] > 24)]
    assert tabs_over_page(page) == 0
    assert [it.kind for it in read_items(page, 1568, 1018)] == ["one", "many", "fill", "fill"]


def test_tabs_beside_the_page_are_left_there():
    beside = [*SIDEBAR, *({**el, "x": el["x"] + 200} for el in PAGE)]
    assert browser_tabs(beside) > 0 and tabs_over_page(beside) == 0


@pytest.mark.parametrize("said", ["Don't do the quiz", "don’t do the quiz", "please do not submit it", "no, don't submit the exam please", "you don't have to answer the questions", "never send it",
    "I don't want you to solve this", "let's not do the homework", "don't click anything", "Do not open Safari.", "hey, don't touch anything", "actually don't start the test yet", "don't close this window"])  # fmt: skip
def test_nothing_is_asked_for(said):
    assert only_forbids(said)


@pytest.mark.parametrize("said", ["don't do the quiz, just read it to me", "don't submit but solve the questions", "solve the quiz but don't submit", "don't forget to open Safari", "do not disturb", "turn on do not disturb",
    "don't stop", "do the quiz", "don't send it before I say so", "don't close Safari, close Zen", "don't click anything, tell me the answer", "don't solve it until I start the timer", "I don't know how to do this quiz",
    "why don't you do the quiz", "can't you do the quiz", "don't you want to solve this", "don't answer question 3 and do the rest", "don't write it so long. Make it short"])  # fmt: skip
def test_something_is_asked_for(said):
    assert not only_forbids(said) and not is_stop(said)


@pytest.mark.parametrize("task", ["Don't do the quiz", "answer this question", "do questions 1 to 4, but do not submit", "tell me the answer to question 2"])
def test_a_plain_submit_is_not_clicked_unasked(task):
    assert sends_unasked(task, "Submit", []) == "hand in the work"


@pytest.mark.parametrize("task", ["do the quiz and submit it", "answer all the questions on this page and submit", "search for shoes", "fill in the search box", "submit"])
def test_a_plain_submit_that_is_asked_for(task):
    assert sends_unasked(task, "Submit", []) == ""


def test_a_small_notice_is_not_the_window_of_the_page():
    from qwenfall.brain.steps import Steps

    brain = Steps.__new__(Steps)
    notice, page, other = [0, 71, 354, 152], [4, 35, 592, 941], [700, 35, 600, 900]
    for wins, kept in (([notice, page], [page]), ([notice, page, other], [page, other]), ([page, other], [page, other]), ([notice], [notice]), ([], [])):
        brain.app_windows = lambda wins=wins: wins
        assert brain._windows() == kept


def test_the_pointer_can_move_before_the_first_line():
    """`cmd_id` did not exist yet: "Task failed: AttributeError"."""
    import inspect

    from qwenfall.server.session import Session

    assert "self.cmd_id = None" in inspect.getsource(Session.__init__)
