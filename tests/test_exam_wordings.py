"""Other words for "solve these questions" (brain/exam.py), 22 December. The wordings are gemma4:26b's.
How many questions, and whether to submit: "don't click submit until I say so" once counted as a yes."""

import json
import math
from pathlib import Path

import pytest

from qwenfall import files
from qwenfall.brain import exam as ex

ROWS = [json.loads(line) for line in (Path(__file__).parent / "data" / "exam_wordings.jsonl").read_text().splitlines()]


def test_every_wording():
    wrong = []
    for r in ROWS:
        t, e = r["said"], ex.exam_request(r["said"])
        if files.about_files(t) or not (
            e is None and ex.on_screen(t)
            if r.get("tell")
            else e == (math.inf if r["n"] == "all" else r["n"], r["submit"]) and ex.relay_to(t) == r.get("chat", "") and (not r.get("only") or ex.tells(t))
        ):
            wrong.append((t, e))
    assert len(ROWS) > 200 and not wrong


@pytest.mark.parametrize(
    "said",
    ["Do this whole quiz but don't click submit until I say so", "Answer all of the questions, no submitting", "Finish this quiz and tell me when to submit",
     "Do the quiz on my screen, I'll submit it myself", "Solve every question on this page without submitting", "Answer all of these but never press submit"],
)  # fmt: skip
def test_no_is_no(said):
    assert not ex.submits_too(said) and (ex.exam_request(said) or (0, False))[1] is False


@pytest.mark.parametrize(
    ("task", "line", "known"),
    [
        ("yo smash through the entire thing and send each one off, submit em", "all | yes | pick | none", "Solve every question on this page, select the answers and submit each one"),
        ("get the whole page done", "all | yes | pick | none", "Solve every question on this page, select the answers"),  # nobody said submit
        ("get the whole page done", "7 | no | pick | none", ""),  # nobody said seven
        ("get the whole page done", "all | no | pick | gemini", "Solve every question on this page, select the answers"),  # nor Gemini
        ("what does this one mean and how do you get it", "1 | no | tell | none", "Solve this question on my screen step by step"),
        ("get the whole page done", "Sure! I can help with that.", ""),
    ],
)
def test_the_small_model_adds_nothing(task, line, known):
    assert ex.in_known_words(task, line) == known


@pytest.mark.parametrize(
    ("said", "asked", "names"),
    [("Solve this question and select the answers, don't submit", (1, False), []), ("solve this and put the answer in the box", (1, False), []),
     ("Fill in the blanks for this question", (1, False), []), ("pick the right answer", (1, False), []), ("Answer this one for me and click it", (1, False), []),
     ("select the correct answers on this page", (math.inf, False), []), ("do question 4 and don't submit", (1, False), [4]), ("Do questions 3 to 5", (3, False), [3, 4, 5]),
     ("answer numbers 2, 5 and 6 and submit", (3, True), [2, 5, 6]), ("solve question 4", None, [4]), ("do this question", None, []), ("explain question 3", None, [3]),
     ("Solve this and type the answer in my notes", None, []), ("make 5 practice questions and answer them", None, []), ("choose the first option in the menu", None, []),
     ("select all files", None, []), ("fill in the form", None, [])],
)  # fmt: skip
def test_one_question_and_numbers(said, asked, names):
    assert (ex.exam_request(said), ex.numbered(said)) == (asked, names)


SETS = ["quiz", "homework", "problem set", "ixl", "unit review", "chapter 4 quiz", "midterm", "final", "lab", "mylab homework", "study plan", "knowledge check"]
WHOLE = [
    "do this whole {}", "keep going until this {} is finished", "don't stop until the {} is done", "get this whole {} done", "take this whole {} for me", "fill out this whole {}",
    "could you please finish up this {}", "do the rest of my {}", "complete every single question on this {}", "can you do my {}", "i need this {} done, do all of it",
]  # fmt: skip


@pytest.mark.parametrize(
    ("end", "submit"),
    [("", False), (", submit each one", True), (" and turn it in", True), (" and check every answer", True), (" without submitting", False), (", I'll submit it myself", False)],
)
def test_every_way_to_name_a_whole_set(end, submit):
    """22 December: "keep going until this homework is finished, submit each one" was no exam at all."""
    assert not [t for w in WHOLE for s in SETS if ex.exam_request(t := w.format(s) + end) != (math.inf, submit)]


@pytest.mark.parametrize(
    "said",
    ["finish my lab report", "take the test tube picture", "remind me to do my homework", "do the final render of this video", "finish the final version of the email",
     "keep going until the video is done", "fill out this form", "study for my final", "open my homework", "clean up my lab folder", "is my quiz done"],
)  # fmt: skip
def test_other_uses_of_those_words(said):
    assert ex.exam_request(said) is None


NOT_SENT = [" but do not click submit", ", don't press the submit button", ", don't hit check", " without submitting anything", ", no submit"]


def test_a_no_to_the_button_is_a_no():
    """22 December: ", don't hit check" was read as "check it", and "do not click submit" as "only tell me"."""
    for no in NOT_SENT:
        for said in ("solve this question and pick the answer", "work out the one on the left and select the answer", "get this one right, pick the answer"):
            assert ex.exam_request(said + no) == (1, False), said + no
        for said in ("solve the next five questions", "get the next 5 problems done", "pick the right choices for the next 5 questions", "solve next 5", "do 5 of these ones"):
            assert ex.exam_request(said + no) == (5, False), said + no
        assert ex.exam_request("answer all the Brightspace questions" + no) == (math.inf, False)


@pytest.mark.parametrize("said", ["explain this question to me", "I don't get this problem", "walk me through this question step by step", "only tell answer for question on screen, no click"])
def test_only_words_are_wanted(said):
    assert ex.exam_request(said) is None and ex.on_screen(said)


def test_a_chat_that_is_to_help():
    for said in ("get Gemini to solve this question and choose what it says", "solve this question with the help of Gemini, select the answer"):
        assert ex.exam_request(said) == (1, False) and ex.relay_to(said) == "Gemini"
