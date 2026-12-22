"""21 December, 13:53, a calculus practice exam through Gemini:
an answer was clicked before Gemini had finished, Gemini was told to give
its letter first, the exam's window needed one click to come forward, and
a question with a graph went to Gemini as text only."""

import asyncio
import time

import pytest

from qwenfall.brain import exam as ex
from qwenfall.brain import steps
from test_dec20_evening import Page, button

FIELD = dict(role="AXTextArea", title="", placeholder="Ask Gemini", x=1000, y=820, w=400, h=40, enabled=True)
TWO_WINDOWS = [[720, 0, 720, 900], [0, 0, 720, 900]]  # Gemini's in front, the exam's behind


@pytest.mark.parametrize(
    ("said", "clean"),
    [
        (
            "the question> A particle moves along according to r(t) = <5t, 1 - 3t, 5 + 4t>, t >= 0. A) 10 B) sqrt(2)",
            "A particle moves along according to r(t) = <5t, 1 - 3t, 5 + 4t>, t >= 0. A) 10 B) sqrt(2)",
        ),
        (
            "Question 2 Spring 2017 Exam 1> Which of the following surfaces describes 4x^2 - y^2 - z^2 = 4 ? A) cone",
            "Question 2 Spring 2017 Exam 1: Which of the following surfaces describes 4x^2 - y^2 - z^2 = 4 ? A) cone",
        ),
        (
            "The domain of the function f(x, y) = ln(x/(y+2)) is> A) y != -2, x > 0 B) y > -2, x > 0",
            "The domain of the function f(x, y) = ln(x/(y+2)) is A) y != -2, x > 0 B) y > -2, x > 0",
        ),
        (
            "the question> If z = (9)/(u+v^2) then the tangent plane is A) -3z + 2u - v = -6 E) z + 9u - 2v = 19</the question>",
            "If z = (9)/(u+v^2) then the tangent plane is A) -3z + 2u - v = -6 E) z + 9u - 2v = 19",
        ),
        ("lim x->inf f(x) = -inf? A) 1 B) 2", "lim x->inf f(x) = -inf? A) 1 B) 2"),
    ],
)
def test_the_reply_form_is_taken_off(said, clean):
    assert ex.clean_copy(said) == clean


def test_the_ask_line_wants_the_letter_last():
    assert "Final answer: <letter>" in ex.ASK_LINE and "Start your reply" not in ex.ASK_LINE


ASKED = "Let z = f(x, y) where f_x = xy^2. Find z_t. A) 14 B) 21 C) 8"


@pytest.mark.parametrize(
    ("reply", "final", "letter"),
    [
        (["Thinking: the answer is B, no wait", "So z_t = 8.", "Final answer: C"], True, "C"),
        (["Final answer: B", "Checking again: it is 21... no.", "**Final answer: C**"], True, "C"),
        (["Answer: B"], True, ""),  # no final answer yet: wait
        (["Answer: B"], False, "B"),  # time is up: what it chose
        (["Thinking", "the answer is (A) because"], False, "A"),
    ],
)
def test_the_last_final_answer(reply, final, letter):
    assert ex.chat_answer(["older chat: Final answer: E", ASKED + ex.ASK_LINE, *reply], ASKED, final=final) == letter


def gemini(monkeypatch, reads):
    """A page whose window text comes in `reads`, one per look."""
    real_sleep = asyncio.sleep
    monkeypatch.setattr(steps.asyncio, "sleep", lambda s: real_sleep(0))
    page = Page("Solve every question using Gemini on the right")
    looks = []

    async def text():
        looks.append(1)
        return reads[min(len(looks), len(reads)) - 1]

    page.page_text = text
    return page, looks


def test_it_waits_until_gemini_has_finished(monkeypatch):
    q = ASKED + ex.ASK_LINE
    reads = [
        ([q, "Thinking"], ["Stop response"]),
        ([q, "z_t = f_x x_t + f_y y_t", "Final answer: C"], ["Stop response"]),  # still writing
        ([q, "z_t = f_x x_t + f_y y_t = 8", "Final answer: C"], []),
        ([q, "z_t = f_x x_t + f_y y_t = 8", "Final answer: C"], []),
        ([q, "z_t = f_x x_t + f_y y_t = 8", "Final answer: C"], []),
    ]
    page, looks = gemini(monkeypatch, reads)
    e = ex.Exam(12, True, number=7, via="Gemini", asked=ASKED, stage="wait", waited=time.monotonic())
    assert asyncio.run(page._exam_wait(e, page.frame)) is None
    assert (e.letter, e.stage) == ("C", "choose") and len(looks) == 5  # the same three times, no Stop button


def test_a_letter_while_it_writes_is_not_taken(monkeypatch):
    monkeypatch.setattr(steps, "CHAT_WAIT_S", 0.5)
    q = ASKED + ex.ASK_LINE
    page, _ = gemini(monkeypatch, [([q, "Final answer: B"], ["Stop response"])])
    e = ex.Exam(12, True, number=7, via="Gemini", asked=ASKED, stage="wait", waited=time.monotonic())
    asyncio.run(page._exam_wait(e, page.frame))
    assert e.letter == "B"  # only once the time was up, as its last word


def test_the_picture_must_say_the_same_letter_twice(monkeypatch):
    said = iter(["", "B", "C", "C"])

    async def picture(_provider, _frame):
        return next(said)

    monkeypatch.setattr(ex, "answer_in_picture", picture)
    page, _ = gemini(monkeypatch, [None])
    e = ex.Exam(12, True, number=7, via="Gemini", asked=ASKED, stage="wait", waited=time.monotonic() - 20)
    asyncio.run(page._exam_wait(e, page.frame))
    assert e.letter == "C"


# The exam's window behind Gemini's ------------------------------------------
def choosing(windows):
    page = Page(
        "Solve every question using Gemini on the right",
        controls=[FIELD, button("A 14", 40, 300, 600, 80), button("C 8", 40, 500, 600, 80)],
    )
    page.app_windows = lambda: windows
    return page, ex.Exam(12, True, number=7, via="Gemini", letter="C", stage="choose")


def test_two_windows_one_click_to_bring_it_forward_and_one_to_choose():
    page, e = choosing(TWO_WINDOWS)
    assert asyncio.run(page._exam_choose(e, page.frame)) == 'click 56 600 "choice C"\nwait 700\nclick 56 600 "choice C"'


@pytest.mark.parametrize("windows", [[[0, 0, 1440, 900]], [], [[0, 0, 720, 900], [720, 0, 720, 900]]])
def test_one_window_or_the_exam_in_front_one_click(windows):
    page, e = choosing(windows)
    assert asyncio.run(page._exam_choose(e, page.frame)) == 'click 56 600 "choice C"'


# A question with a graph: Gemini gets a screenshot ---------------------------
def relaying(monkeypatch, copied, windows):
    async def copy(_provider, frame, seconds=120.0):
        return copied

    monkeypatch.setattr(ex, "copy_question", copy)
    page = Page("Solve every question using Gemini on the right", controls=[FIELD])
    page.app_windows = lambda: windows
    return page, ex.Exam(12, True, number=7, via="Gemini")


GRAPH = "Identify the relative/local maxima of the function shown in the graph below. A) (-3, -1), (-1, 2) E) (-1, 2), (3, 5)"


def test_a_graph_goes_to_gemini_as_a_screenshot_of_the_exams_window(monkeypatch):
    page, e = relaying(monkeypatch, GRAPH, TWO_WINDOWS)
    lines = asyncio.run(page._exam_relay(e, page.frame)).split("\n")
    assert lines[0] == "copy 0 0 500 1000"  # the exam's window: the left half
    assert lines[1].startswith("click ") and lines[2:] == ["press cmd+v", "wait 2500"]
    lines = asyncio.run(page._exam_picture(e, page.frame)).split("\n")  # it is there: now the question
    assert (
        lines[0].startswith("click ")
        and lines[1] == f'type "{GRAPH}{ex.FIGURE_LINE}{ex.ASK_LINE}"'
        and lines[2] == "press return"
    )


def test_in_one_window_the_part_left_of_the_chat(monkeypatch):
    page, e = relaying(monkeypatch, GRAPH, [[0, 0, 1440, 900]])
    assert (
        asyncio.run(page._exam_relay(e, page.frame)).split("\n")[0] == "copy 0 0 806 1000"
    )  # up to 40 px before the field (x 1200)


def test_a_question_without_a_figure_goes_as_text(monkeypatch):
    text = "If f(x, y) = ln(xy^2 + x) find f_xy. A) 0 B) (-2y)/(xy^2 + x)^2"
    page, e = relaying(monkeypatch, text, TWO_WINDOWS)
    lines = asyncio.run(page._exam_relay(e, page.frame)).split("\n")
    assert lines[0].startswith("click ") and lines[1] == f'type "{text}{ex.ASK_LINE}"' and len(lines) == 3


def test_no_windows_known_the_part_left_of_the_chat(monkeypatch):
    page, e = relaying(monkeypatch, GRAPH, [])
    page.app_windows = None
    assert asyncio.run(page._exam_relay(e, page.frame)).split("\n")[0] == "copy 0 0 806 1000"


def test_a_chat_on_the_left_and_no_windows_known_no_screenshot(monkeypatch):
    page, e = relaying(monkeypatch, GRAPH, [])
    page.shown = [dict(FIELD, x=100)]
    lines = asyncio.run(page._exam_relay(e, page.frame)).split("\n")
    assert lines[0].startswith("click ") and lines[-1] == "press return" and ex.FIGURE_LINE not in lines[-2]


# 15:51: Submit not found, the scrolls went into Gemini's window ---------------
@pytest.mark.parametrize(
    "task",
    [
        "Can you go through every single question in this exam, solve every single question, give Gemini the question, "
        "take the answer, press submit and next, and do it for all of them.",
        "Tell Gemini each question on this quiz and pick its answer",
        "Show Gemini every problem on this homework and choose what it says",
    ],
)
def test_give_gemini_the_question(task):
    assert ex.relay_to(task) == "Gemini" and ex.exam_request(task) is not None


def test_showing_gemini_a_video_is_no_exam():
    assert ex.exam_request("show Gemini this video") is None


def scrolling(windows, controls=(FIELD,), at=None):
    page = Page("Solve every question using Gemini on the right", controls=list(controls))
    page.app_windows = (lambda: windows) if windows is not None else None
    return page, ex.Exam(12, True, number=3, via="Gemini", at=at)


@pytest.mark.parametrize(
    ("windows", "controls", "at", "line"),
    [
        (TWO_WINDOWS, (FIELD,), (111, 727), "scroll 250 500 0 800"),  # the window of the last choice clicked
        (TWO_WINDOWS, (FIELD,), None, "scroll 250 500 0 800"),  # the window without Gemini's field
        ([[0, 0, 1440, 900]], (FIELD,), None, "scroll 403 500 0 800"),  # one window: the part left of the field
        ([[0, 0, 1440, 900]], (), None, "scroll 500 500 0 800"),  # no chat: the front window
        (None, (), None, "scroll 500 550 0 800"),  # nothing known: as before
    ],
)
def test_the_exam_scrolls_in_its_own_window(windows, controls, at, line):
    page, e = scrolling(windows, controls, at)
    assert asyncio.run(page._exam_scroll(e, page.frame, 800)) == line


def test_looking_for_submit_scrolls_the_exam_not_gemini():
    page, e = scrolling(TWO_WINDOWS, (FIELD, button("A 14", 40, 300, 600, 80)), at=(111, 727))
    e.stage = "submit"

    async def no_button(*_a, **_kw):
        return None

    page._button = no_button
    assert asyncio.run(page._exam_submit(e, page.frame)) == "scroll 250 500 0 800"


# 16:09: "the AI chatbot I have on the right" named no chat ---------------------
@pytest.mark.parametrize(
    ("task", "via"),
    [
        (
            "So I have an exam opened up. Can you copy the exam, put it into the AI chatbot I have on the right of my screen, "
            "and then get the answer from them, pick the correct answer, press submit, and next. And do the entire exam.",
            ex.SOME_CHAT,
        ),
        ("Ask the AI on the right each question of this test and choose its answer", ex.SOME_CHAT),
        ("Paste each question into the chat and pick what it says, for the whole quiz", ex.SOME_CHAT),
        ("Paste each question into ChatGPT and pick its answer, for the whole quiz", "ChatGPT"),
        ("Solve every question on this exam. Don't use AI. Pick the answer and press submit.", ""),
        ("Go through this exam without ChatGPT: pick each answer and submit it", ""),
        (
            "Go through this exam. Look at the question, find the answer, click on the answer, press submit, and then press next.",
            "",
        ),
    ],
)
def test_a_chat_without_its_name(task, via):
    assert ex.relay_to(task) == via and ex.exam_request(task) is not None


def test_no_chat_field_on_the_screen_the_solver_works_it_out(monkeypatch):
    async def copy(_provider, frame, seconds=120.0):
        return "If f(x, y) = ln(xy^2 + x) find f_xy. A) 0 B) (-2y)/(xy^2 + x)^2"

    async def nowhere(*_a, **_kw):
        return None

    monkeypatch.setattr(ex, "copy_question", copy)
    monkeypatch.setattr(steps, "find", nowhere)
    page = Page("Put each question into the AI chatbot on the right")
    e = ex.Exam(12, True, number=1, via=ex.SOME_CHAT)
    assert asyncio.run(page._exam_relay(e, page.frame)) is None and e.via == "" and e.stage == "read"


def test_a_named_chat_without_its_field_says_so(monkeypatch):
    async def copy(_provider, frame, seconds=120.0):
        return "If f(x, y) = ln(xy^2 + x) find f_xy. A) 0 B) (-2y)/(xy^2 + x)^2"

    async def nowhere(*_a, **_kw):
        return None

    monkeypatch.setattr(ex, "copy_question", copy)
    monkeypatch.setattr(steps, "find", nowhere)
    page = Page("Put each question into Gemini")
    e = ex.Exam(12, True, number=1, via="Gemini")
    assert "I found no field to write to Gemini" in asyncio.run(page._exam_relay(e, page.frame))


# The owner, 21 December: no answer from the chat, the same question again ------
def stuck_chat(monkeypatch, reads, still=0.05, busy=10.0):
    monkeypatch.setattr(steps, "CHAT_STILL_S", still)
    monkeypatch.setattr(steps, "CHAT_STILL_BUSY_S", busy)
    page, looks = gemini(monkeypatch, reads)
    return page, ex.Exam(12, True, number=4, via="Gemini", asked=ASKED, stage="wait", waited=time.monotonic())


def test_no_reply_the_same_question_goes_again(monkeypatch):
    q = ASKED + ex.ASK_LINE
    page, e = stuck_chat(monkeypatch, [([q], [])])
    assert asyncio.run(page._exam_wait(e, page.frame)) is None
    assert (e.stage, e.resend, e.asks) == ("read", True, 1)

    async def no_copy(*_a, **_kw):
        raise AssertionError("copied again")

    monkeypatch.setattr(ex, "copy_question", no_copy)
    page.shown = [FIELD]
    lines = asyncio.run(page._exam_relay(e, page.frame)).split("\n")
    assert (
        lines[-2] == f'type "{ASKED}{ex.ASK_LINE}"'
        and lines[-1] == "press return"
        and e.stage == "wait"
        and not e.resend
    )


def test_stuck_while_writing_its_stop_button_is_pressed_first(monkeypatch):
    q = ASKED + ex.ASK_LINE
    page, e = stuck_chat(monkeypatch, [([q, "Thinking"], ["Stop response"])], still=10.0, busy=0.05)
    page.shown = [FIELD, button("Stop response", 1300, 820, 40, 40)]
    assert asyncio.run(page._exam_wait(e, page.frame)) == 'click 917 933 "Stop response"'
    assert (e.stage, e.resend, e.asks) == ("read", True, 1)


def test_three_times_without_an_answer_it_stops(monkeypatch):
    q = ASKED + ex.ASK_LINE
    page, e = stuck_chat(monkeypatch, [([q], [])])
    e.asks = steps.CHAT_ASKS - 1
    assert "Gemini gave no answer I could read for question 4" in asyncio.run(page._exam_wait(e, page.frame))


def test_an_answer_starts_the_count_again(monkeypatch):
    q = ASKED + ex.ASK_LINE
    page, e = stuck_chat(monkeypatch, [([q, "Final answer: C"], [])], still=10.0)
    e.asks = 1
    asyncio.run(page._exam_wait(e, page.frame))
    assert (e.letter, e.asks) == ("C", 0)


def test_a_reply_that_keeps_coming_is_not_stuck(monkeypatch):
    q = ASKED + ex.ASK_LINE
    reads = [([q, "Thinking" + "." * i], ["Stop response"]) for i in range(6)] + [([q, "Final answer: B"], [])] * 3
    page, e = stuck_chat(monkeypatch, reads, still=10.0, busy=10.0)
    asyncio.run(page._exam_wait(e, page.frame))
    assert (e.letter, e.asks) == ("B", 0)
