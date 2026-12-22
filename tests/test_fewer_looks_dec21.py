"""21 December: an exam through Gemini made the 4B look at the screen every
2 to 3 s. What the page's own controls say plainly is read from them; the
4B looks only when they do not say it."""

import asyncio

import pytest

from qwenfall.brain import exam as ex
from test_dec20_evening import Page, button


def text(value, x, y, w=200, h=40):
    return dict(role="AXStaticText", value=value, x=x, y=y, w=w, h=h, enabled=True)


@pytest.fixture
def looks(monkeypatch):
    asked = []

    async def number(_provider, _frame):
        asked.append("number")
        return 9

    async def after(_provider, _frame):
        asked.append("after")
        return "right"

    monkeypatch.setattr(ex, "question_number", number)
    monkeypatch.setattr(ex, "after_submit", after)
    return asked


SIDEBAR = [button(f"Question {n}", 0, 100 + 60 * n, 300, 50, role="AXLink") for n in range(1, 8)]
SIDEBAR_TEXT = [text(f"Question {n}", 20, 105 + 60 * n) for n in range(1, 8)]  # the words inside the links


def test_the_heading_is_read_from_the_page(looks):
    page = Page(
        "Go through this exam",
        controls=[*SIDEBAR, *SIDEBAR_TEXT, text("Question 7", 400, 90), text("Spring 2025 Exam 2", 400, 140)],
    )
    assert asyncio.run(page._question_number(page.frame)) == 7 and looks == []


@pytest.mark.parametrize(
    "controls",
    [
        [*SIDEBAR_TEXT],  # the list's words outside any link: several numbers
        [text("Question 3 of 12", 400, 90)],  # not a heading alone
        [],  # nothing known
    ],
)
def test_otherwise_the_4b_reads_it(looks, controls):
    page = Page("Go through this exam", controls=controls)
    assert asyncio.run(page._question_number(page.frame)) == 9 and looks == ["number"]


def test_submit_gone_and_retry_there_means_sent(looks):
    page = Page(
        "Go through this exam",
        controls=[button("Next", 1300, 800), button("Retry", 1100, 800), button("Show Video", 200, 800)],
    )
    assert asyncio.run(page._sent_by_controls(page.frame, ex.Exam(12, True))) == "sent"


def test_next_where_submit_was_means_sent(looks):
    page = Page(
        "Go through this exam",
        controls=[button("Next", 1300, 800), button("Show Video", 200, 800), button("Scratchpad", 1100, 800)],
    )
    assert asyncio.run(page._sent_by_controls(page.frame, ex.Exam(12, True, submit_at=(1350, 820)))) == "sent"


def test_the_next_arrow_at_the_top_is_no_proof(looks):
    page = Page(
        "Go through this exam",
        controls=[button("Next", 1350, 100), button("Show Video", 200, 800), button("Scratchpad", 1100, 800)],
    )
    assert asyncio.run(page._sent_by_controls(page.frame, ex.Exam(12, True, submit_at=(1350, 820)))) is None


def test_a_dialog_in_front_of_the_page_says_so(looks):
    page = Page(
        "Go through this exam",
        controls=[
            button("OK", 700, 450, layer="dialog"),
            button("Cancel", 600, 450, layer="dialog"),
            button("Show Video", 200, 800),
        ],
    )
    assert asyncio.run(page._sent_by_controls(page.frame, ex.Exam(12, True))) == "dialog"


# 17:37: "What do we do with your submission?" passed for a question again ------
TWO_WINDOWS = [[720, 0, 720, 900], [0, 0, 720, 900]]  # Gemini's in front, the exam's behind
AFTER_SUBMIT = [
    button("Scratchpad", 380, 800),
    button("Retry", 520, 800),
    button("Next", 640, 800),
    dict(role="AXLink", title="What do we do with your submission?", x=420, y=860, w=280, h=20, enabled=True),
]
GEMINI_DIALOG = [
    button("Got it", 1000, 300, layer="dialog"),
    dict(role="AXStaticText", value="Try Gemini in Chrome", x=900, y=260, w=300, h=20, enabled=True, layer="dialog"),
]


def test_a_dialog_in_geminis_window_is_not_the_exams(looks):
    page = Page("Go through this exam", controls=[*AFTER_SUBMIT, *GEMINI_DIALOG])
    page.app_windows = lambda: TWO_WINDOWS
    e = ex.Exam(12, True, number=1, via="Gemini", submit_at=(650, 820))
    assert asyncio.run(page._sent_by_controls(page.frame, e)) == "sent"


def test_the_pages_next_wins_over_a_dialog_element(looks):
    """Without the windows known: the page's own Next and Retry are there, so it went on."""
    page = Page("Go through this exam", controls=[*AFTER_SUBMIT, *GEMINI_DIALOG])
    assert asyncio.run(page._sent_by_controls(page.frame, ex.Exam(12, True))) == "sent"


def test_after_submit_with_a_dialog_elsewhere_it_goes_on(looks):
    page = Page("Go through this exam", controls=[*AFTER_SUBMIT, *GEMINI_DIALOG])
    page.app_windows = lambda: TWO_WINDOWS
    e = ex.Exam(12, True, number=1, via="Gemini", letter="C", stage="sent", submit_at=(650, 820))
    assert asyncio.run(page._exam_sent(e, page.frame)) is None
    assert e.stage == "next" and e.done[-1][3] == "sent" and looks == []


def test_the_4bs_dialog_is_overruled_by_the_pages_next(monkeypatch, looks):
    async def dialog(_provider, _frame):
        return "dialog"

    monkeypatch.setattr(ex, "after_submit", dialog)
    page = Page(
        "Go through this exam",
        controls=[*AFTER_SUBMIT, dict(button("Submit", 640, 800), enabled=False), *GEMINI_DIALOG],
    )
    e = ex.Exam(12, True, number=1, via="Gemini", letter="C", stage="sent", submit_at=(650, 820))
    page.app_windows = lambda: TWO_WINDOWS
    assert asyncio.run(page._exam_sent(e, page.frame)) is None and e.stage == "next"


@pytest.mark.parametrize(
    "controls",
    [
        [
            button("Submit", 1300, 800),
            button("Next", 1350, 100),
            button("Show Video", 200, 800),
        ],  # still there: the 4B tells
        [],
        [button("Next", 1300, 800)],  # too little to go by
    ],
)
def test_the_4b_looks_when_the_controls_do_not_say(looks, controls):
    page = Page("Go through this exam", controls=controls)
    assert asyncio.run(page._sent_by_controls(page.frame, ex.Exam(12, True))) is None


def test_after_submit_no_look_when_submit_is_gone(looks):
    page = Page(
        "Go through this exam",
        controls=[button("Next", 1300, 800), button("Retry", 1100, 800), button("Show Video", 200, 800)],
    )
    e = ex.Exam(12, True, number=4, letter="B", text="21", stage="sent")
    assert asyncio.run(page._exam_sent(e, page.frame)) is None
    assert e.done[-1][3] == "sent" and e.stage == "next" and looks == []
