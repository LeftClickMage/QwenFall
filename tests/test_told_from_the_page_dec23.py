"""23 December, live in Zen: "tell me the answer to question 4 on my screen, don't click anything" (an example of the
README) was answered "12" for 12 times 12. The word "click" kept it from the solver, and the small model had only the
picture. Now the solver gets the page's own words."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from qwenfall.brain import solver
from qwenfall.brain import steps as st
from qwenfall.brain.exam import exam_request, on_screen, only_tells

PAGE = [el for el in json.loads((Path(__file__).parent / "data" / "zen_tabs_over_page.json").read_text())[28:] if el["y"] > 60]


@pytest.mark.parametrize("said", ["tell me the answer to question 4 on my screen, don't click anything", "tell me the answer to the question on my screen, don't click anything", "give me the answers to questions 1 to 4 but don't click",
    "tell me the answers, don't click anything", "answer question 4 but don't click anything", "what is the answer to question 2? don't touch anything", "just give me the answer to this question, no clicking"])  # fmt: skip
def test_the_solver_answers_and_nothing_is_clicked(said):
    assert only_tells(said) and on_screen(said) and exam_request(said) is None
    assert asyncio.run(solver.is_problem(None, said))  # without asking the small model


@pytest.mark.parametrize("said", ["click the link, don't click anything else", "open Safari", "send it to Nora", "press the button", "quickly, tell me the answer to question 4, don't click anything"])
def test_something_else_is_not(said):
    assert not asyncio.run(solver.is_problem(None, said))


def told(monkeypatch, task, answers, controls=PAGE, app="Zen"):
    asked = []

    async def solve(provider, items, shot, *a, **k):
        asked.append([it.number for it in items])
        return {i: answers[it.number] for i, it in enumerate(items) if it.number in answers}

    async def items_now(frame, fresh=False):
        from qwenfall.brain.sheet import read_items

        return read_items(controls, 1568, 1018), controls

    monkeypatch.setattr(st, "solve", solve)
    b = st.Steps.__new__(st.Steps)
    b.task, b.solver, b.provider, b._named_chat = task, None, None, ""
    b.frontmost_app, b._items_now, b._log = lambda: app, items_now, lambda *a, **k: None
    return asyncio.run(b._tell_items(SimpleNamespace(width=1568, height=1018))), asked


ANSWERS = {1: (["B"], "Water is H2O."), 2: (["A", "C"], ""), 3: (["8"], ""), 4: (["144"], "12 times 12 is 144.")}


def test_the_question_that_was_named(monkeypatch):
    said, asked = told(monkeypatch, "tell me the answer to question 4 on my screen, don't click anything", ANSWERS)
    assert asked == [[4]] and "Question 4: 144." in said and "Question 1" not in said and said.endswith('done "answered"') and "click" not in said


def test_all_of_them(monkeypatch):
    said, asked = told(monkeypatch, "tell me the answers to questions 1 to 4, don't click anything", ANSWERS)
    assert asked == [[1, 2, 3, 4]] and all(x in said for x in ("Question 1: H2O", "Question 2: Mars and Saturn", "Question 3: 8", "Question 4: 144"))


@pytest.mark.parametrize("task", ["tell me the answer to question 9, don't click anything", "tell me the answer to the question on my screen, don't click anything", "explain question 4", "how do I solve question 4"])
def test_left_to_the_picture(monkeypatch, task):
    """Not on the screen, one of four, or how it is worked out."""
    assert told(monkeypatch, task, ANSWERS) == ("", [])


def test_no_answer_and_no_browser(monkeypatch):
    task = "tell me the answer to question 4, don't click anything"
    assert told(monkeypatch, task, {})[0] == "" == told(monkeypatch, task, ANSWERS, app="Preview")[0]
