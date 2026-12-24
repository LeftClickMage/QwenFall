"""22 December 2026, 20:02 to 20:05: exams on Boilerexams, which had worked on the 21st, ended with "I could not solve
the question on this page". brain/sheet.py, one night old and tried on made-up pages only, took the tabs in Safari's
sidebar for a question that the user had answered, and the page's own choices for a quiz of its own. The controls here
are those of two real question pages, read in WebKit; the tabs and the chat stand where they stood."""

import asyncio
import json
from pathlib import Path

import pytest

from qwenfall.brain import sheet as sh
from qwenfall.types import Frame
from test_dec20_evening import Page

PAGES = json.loads((Path(__file__).parent / "data" / "boilerexams_controls.json").read_text())
W, H = 1568, 980
LEFT, RIGHT = [0, 34, 780, 940], [784, 34, 784, 940]
RUNS = [
    "Use Gemini on the right side of my screen to solve the exam on the left side of my screen. Copy the question, put it into Gemini, select the correct answer, press submit and next, and do this for every single question in the exam.",
    "Solve the question on screen, select the answer, press submit, and then press next, and then repeat for every single question.",
    "Solve the question on screen and select the correct answer.",
]


def tabs(x, ids=True):
    """The narrow sidebar of a window that begins at x: a heading, and tabs that say they are radio buttons."""
    names = ["Inbox", "Time Sheet", "Fall 2017 Exam 1", "A recipe", "Weather", "Music"]
    out = [dict(role="AXStaticText", value="31 Tabs", x=x + 10, y=132, w=60, h=16)]
    for i, name in enumerate(names):
        out.append(dict(role="AXRadioButton", title=name, x=x + 8, y=153 + 32 * i, w=32, h=31, enabled=True, value="1" if i == 2 else "0", **({"id": "TabBarTab?isNarrow=true"} if ids else {})))
    return out


def exam(name, picked=None):
    out = []
    for el in PAGES[name]:
        y = round(90 + el["y"] * 0.87)
        if y < H:
            out.append({**el, "x": round(50 + el["x"] * 0.81), "w": round(el["w"] * 0.81), "y": y, "h": round(el["h"] * 0.87), "enabled": True})
    if picked is not None:
        [el for el in out if el["role"] == "AXRadioButton"][picked]["value"] = "1"
    return out


GEMINI = [
    dict(role="AXStaticText", value="Question 15 Which of these is a prime number, and why is it one?", x=1081, y=199, w=400, h=16),
    *(dict(role="AXButton", title=t, x=1100 + 60 * i, y=240, w=50, h=32, enabled=True) for i, t in enumerate(["Collapse", "Copy prompt", "Edit"])),
    dict(role="AXTextArea", title="Enter a prompt for Gemini", label="Enter a prompt for Gemini", x=969, y=931, w=450, h=21, value="\n", enabled=True),
]


def page(task, controls, windows):
    p = Page(task, controls=controls)
    p.frame = Frame(b"", W, H, 1.0, seq=1)
    p.app_windows = lambda: windows
    p.exam_left = p.solver = p._reading = None
    return p


@pytest.mark.parametrize("front", ["exam", "gemini"])
@pytest.mark.parametrize("task", RUNS, ids=["with Gemini", "every question", "one question"])
@pytest.mark.parametrize("name", ["q3", "q5"], ids=["formulas", "five graphs"])
@pytest.mark.parametrize("picked", [None, 1], ids=["fresh", "a choice is selected"])
def test_boilerexams_is_left_to_the_exam_code(front, task, name, picked):
    controls = [*tabs(0), *exam(name, picked), *tabs(784), *GEMINI]
    p = page(task, controls, [LEFT, RIGHT] if front == "exam" else [RIGHT, LEFT])
    assert asyncio.run(p._work_sheet(p.frame, 1)) == "" and p._sheet is None


@pytest.mark.parametrize("ids", [True, False], ids=["Safari", "Helium"])
def test_the_tabs_of_a_sidebar_are_no_question(ids):
    quiz = [dict(role="AXStaticText", value="Which organelle makes most of the ATP?", x=300, y=200, w=300, h=20)]
    quiz += [dict(role="AXRadioButton", title=t, x=300, y=240 + 36 * i, w=14, h=14, value="0", enabled=True) for i, t in enumerate(["Nucleus", "Mitochondrion", "Ribosome"])]
    (it,) = sh.read_items([*tabs(0, ids), *quiz], W, H)
    assert [c for c, _ in it.choices] == ["Nucleus", "Mitochondrion", "Ribosome"] and "Tabs" not in it.text


def test_the_buttons_of_a_chat_are_no_choices():
    assert sh.read_items(GEMINI, W, H) == []


def test_the_exam_code_reads_the_page():
    """The number and the choices, in the exam's window only."""
    p = page(RUNS[0], [*tabs(0), *exam("q3"), *tabs(784), *GEMINI], [LEFT, RIGHT])
    assert asyncio.run(p._question_number(p.frame, None)) == 3
    shown = asyncio.run(p._choices_shown(None, p.frame, tuple(LEFT)))
    assert list(shown) == list("ABCDE") and all(50 < x < 780 for x, _ in shown.values())


def test_the_right_answer_is_no_side_of_the_screen():
    p = page("Select the right answer on this page", [], [LEFT, RIGHT])
    assert p._side_area(p.frame) is None
    p.task = "Select the right answer for the question on the left"
    assert p._side_area(p.frame)[0] == 0
