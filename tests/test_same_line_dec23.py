"""23 December: on "do this for every single question" the 4B wrote "press return" 463 times in one reply, and all of
them were pressed. And one look too early said that no exam was open, so the model did the exam its own way."""

import asyncio

import pytest

from qwenfall.brain import exam as ex
from qwenfall.brain.stream_guard import same_lines_allowed
from test_brain import _live
from test_exam_pictures_dec21 import FIELD, Page

EXAM = "Use Gemini on the right side of my screen to solve the exam. Do this for every single question in the exam."


@pytest.mark.parametrize(
    "line, task, most",
    [
        ("press return", EXAM, 3),
        ("press cmd+w", "close these tabs", 3),
        ("press cmd+w", "close 8 tabs", 8),
        ("press return", "add twelve empty lines", 12),
        ("press down", "select the last row", 30),
        ("scroll 500 500 0 800", "find the price", 30),
    ],
)
def test_how_often_a_line_may_stand_in_a_row(line, task, most):
    assert same_lines_allowed(line, task) == most


def _returns(task, times):
    brain, _, _, _ = _live("click 100 200\n" + "press return\n" * times + 'done "ok"\n', max_turns=1)
    ran = [t.command for t in asyncio.run(brain.run(task)).timings]
    return ran.count("press return"), 'done "ok"' in ran


def test_a_reply_that_writes_one_key_for_ever_is_cut_off():
    assert _returns(EXAM, 400) == (3, False)
    assert _returns("press return 20 times", 20)[0] == 20


def test_the_first_look_for_a_question_is_taken_again(monkeypatch):
    looks = []

    async def number(*_a):
        looks.append(1)
        return None if len(looks) == 1 else 4

    async def frame(before, *_a, **_k):
        return before

    async def choose(e, _frame):
        return f"asked {e.number}"

    page = Page("Solve every question using Gemini on the right", controls=[FIELD])
    page._new_frame, page._question_number, page._leads = frame, number, lambda: True
    page.frontmost_app = lambda: "Zen"
    for stage in ("ask", "read", "relay", "solve"):
        if hasattr(page, f"_exam_{stage}"):
            setattr(page, f"_exam_{stage}", choose)
    assert asyncio.run(page._work_exam(page.frame, 1)) == "asked 4" and len(looks) == 2
    assert ex.exam_request(page.task) is not None
