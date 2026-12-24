"""23 December: practice questions and forms on made-up sites (questions_site_dec23b.py). A site does what is clicked and
typed; the models are stand-ins. What counts most is what must not happen: a wrong choice left, a question skipped or sent
twice, Submit when they said not to, an endless loop, something in a form that nobody gave."""

import inspect
import itertools
import math
import random

import pytest

from questions_site_dec23b import BANK, TF, World, judge, make, one_form, play, run
from test_plain_question_dec23 import el, page
from test_sheet_dec22 import H, W, control, text

from qwenfall.brain import exam as ex
from qwenfall.brain import forms, loop, steps
from qwenfall.brain import sheet as sh

ALL = math.inf
EACH, NOT_SENT = "Solve every question in this exam, press submit and next", "Do all the questions in this quiz but do not submit anything"
TWO, TWO_NOT_SENT = "Solve the next 2 questions, select the answer and submit each one", "Do the next 2 questions without submitting"


def pressed(w, what):
    return [n for act, n, _ in w.log if act == what]


# ---------------------------------------------------------------- one question at a time
TASKS = [(EACH, ALL, True), (NOT_SENT, ALL, False), (TWO, 2, True), (TWO_NOT_SENT, 2, False), ("Solve this question and select the answer", 1, False), ("Solve this question, select the answer and submit it", 1, True)]


@pytest.mark.parametrize("seed", range(12))
def test_made_up_exams(seed):
    """Ten pages each: other controls, letters, headings, buttons, chats, screens."""
    r = random.Random(seed)
    for _ in range(10):
        task, count, submits = r.choice(TASKS)
        o = dict(
            role=r.choice(["AXRadioButton", "AXRadioButton", "AXButton", "AXLink", "AXStaticText"]), big=True, label=r.choice(["A", "A.", "A)", "(A)", "a.", "1."]), heads=r.choice(["Question {n}", "Question {n} of {of}", "{n}.", ""]),
            start=r.choice([1, 12]), k=r.choice([2, 3, 4, 5, 8]), submit=r.choice(["Submit", "Check answer", "Submit answer"]), after=r.choice(["replace", "retry", "both", "auto"]), next=r.choice(["Next", "Next question", "Continue"]),
            end=r.choice(["You finished the exam.", "Your score: 3 / 3", "All done"]), tabs=r.random() < 0.3, tall=r.choice([0, 0, 8, 22]), cols=r.choice([1, 1, 2]), pre=r.choice([None, None, 1]), last=r.random() < 0.4,
            topnext=r.random() < 0.2, sidebar=r.random() < 0.2, dialog=r.random() < 0.12, lag=r.choice([0, 0, 1, 2, 3]), submit_at=r.choice(["right", "left", "mid"]), bank=TF if r.random() < 0.1 else BANK,
        )  # fmt: skip
        if r.random() < 0.25:
            o |= dict(chat="window", tabs=False, chat_mode=r.choice(["ok", "ok", "silent", "lost"]), reply=r.choice([3, 20, 70]))
            task = f"Use Gemini on the right side. {task}"
        w = run(task, **o)
        bad, short, _ = judge(w, count, submits)
        assert not bad, (task, o, bad, w.log)
        # A dialog, a chat that says nothing and a page that wants Submit first are the user's: it stops and says so.
        users = o["dialog"] and submits or o.get("chat_mode", "ok") != "ok" or not submits and count > 1 and o["after"] != "both"
        assert not short or users and w.said, (task, o, w.log, w.said)


@pytest.mark.parametrize("heads", ["", "Question {n}"])
def test_a_page_that_goes_on_by_itself_after_submit(heads):
    """Its Next would leave the new question out, and its Submit send that one in empty."""
    w = run(EACH, after="auto", heads=heads, topnext=True, role="AXLink")
    assert judge(w, ALL, True) == ([], False, [0, 1, 2]) and pressed(w, "submit") == [0, 1, 2] and not pressed(w, "next")


def test_the_question_was_below_the_text_that_was_read_first():
    w = run(f"Use Gemini on the right side. {TWO}", after="auto", heads="{n}.", role="AXStaticText", label="A.", tall=22, chat="window", topnext=True, submit_at="left")
    assert judge(w, 2, True) == ([], False, [0, 1]) and pressed(w, "submit") == [0, 1]


@pytest.mark.parametrize("lag", [0, 2, 3])
def test_questions_without_a_number_are_not_skipped(lag):
    w = run(EACH, after="both", heads="", role="AXLink", lag=lag)
    assert judge(w, ALL, True) == ([], False, [0, 1, 2]) and pressed(w, "submit") == [0, 1, 2]


def test_submit_is_not_pressed_on_and_on(monkeypatch):
    """A page whose Submit does nothing."""
    was = World.press_now
    monkeypatch.setattr(World, "press_now", lambda self, act, el: self.log.append((act, self.i, None)) if act == "submit" else was(self, act, el))
    w = run("Solve this question, select the answer and submit it", role="AXLink")
    assert len(pressed(w, "submit")) == 3 and "did not take the answer" in w.said[0]


def test_a_browser_tab_called_question_7_is_not_the_heading():
    w = run(EACH, tabs=True, heads="Question {n}", role="AXLink")
    assert judge(w, ALL, True) == ([], False, [0, 1, 2])


@pytest.mark.parametrize(("label", "role"), [("a.", "AXLink"), ("1.", "AXStaticText"), ("A.", "AXStaticText"), ("A", "AXRadioButton")])
@pytest.mark.parametrize("chat", ["window", None])
def test_the_choices_below_the_screen_are_read_too(label, role, chat):
    """Without submitting, the best of the choices on the screen was taken; the right one is the last."""
    w = run(f"{'Use Gemini on the right side. ' if chat else ''}{TWO_NOT_SENT}", role=role, label=label, k=8, last=True, tall=8, after="both", chat=chat, topnext=True)
    assert judge(w, 2, False) == ([], False, [0, 1])


def test_a_page_that_wants_submit_first():
    w = run(NOT_SENT, after="replace", role="AXLink")
    assert not pressed(w, "submit") and w.chosen == {0: 0} and "you said not to submit" in w.said[0]


def test_rows_of_choices_in_small_letters_or_numbers():
    assert ex.small_row(["Which gas?", "a. Oxygen", "b. Neon", "c. Argon", "Submit"]) == ["a. Oxygen", "b. Neon", "c. Argon"]
    assert ex.small_row(["Which gas?", "1. Oxygen", "2. Neon", "3. Argon"]) == ["1. Oxygen", "2. Neon", "3. Argon"]
    assert ex.small_row(["Homework", "1. Solve x + 1 = 2", "2. Solve x + 2 = 4", "3. Solve 2x = 2"]) == []  # a worksheet's questions
    assert ex.small_row(["a. Oxygen", "c. Argon"]) == [] and ex.one_choice("What is it? A) 3") and not ex.one_choice("What is it? A) 3 B) 4")


# ---------------------------------------------------------------- many questions on a page
@pytest.mark.parametrize("seed", range(5))
def test_made_up_quizzes_on_one_page(seed):
    """Ten pages each, with 2 to 9 questions of all kinds."""
    r = random.Random(100 + seed)
    for _ in range(10):
        qs = make(r)
        while len(qs) < 2:
            qs = make(r)
        submits = r.random() < 0.5
        task = r.choice(["Do this whole quiz and submit it", "Answer every question on this page and submit"] if submits else ["Do this whole quiz but don't submit it", "Answer every question on this page"])
        o = dict(heads=r.choice(["Question {n}", "{n}.", "Question {n} of {of}", ""]), inline=r.random() < 0.3, label=r.choice(["", "A.", "a)"]), named=r.random() < 0.7, cols=r.choice([1, 1, 2]), space=r.choice([16, 40]), submit=r.choice(["Submit Quiz", "Submit", "Finish attempt"]))
        w = play(task, qs, **o)
        assert not w.garbled and {i: w.vals.get(i) for i in range(len(qs))} == {i: q["right"] for i, q in enumerate(qs)}, (o, qs, w.log)
        assert len(w.sent) == submits and w.turns < 115, (task, o, w.log)


def test_the_question_under_a_blank_is_a_question_of_its_own():
    quiz = [text("Solve 2x = 8. What is x?", 60, 200, 240), control("AXTextField", "", 60, 236, value=""), text("Which gas do plants take in?", 60, 300, 280)]
    for i, c in enumerate(["Oxygen", "Neon"]):
        quiz += [control("AXRadioButton", c, 60, 340 + 34 * i, 14, 14, value="0"), text(c, 82, 337 + 34 * i, 80)]
    one, two = sh.read_items(quiz, W, H)
    assert (one.kind, two.kind) == ("fill", "one") and "gas" not in one.text and "gas" in two.text


@pytest.mark.parametrize("name", ["Continue", "Confirm", "Done", "Start", "Pause", "Highlight", "Mark for review"])
def test_the_buttons_of_the_page_are_no_answers(name):
    tiles = [text("Which equation has the solution x = 6?", 60, 200, 400), *(control("AXButton", c, 60 + 190 * i, 260, 170, 50) for i, c in enumerate(["2x + 1 = 11", "4x - 9 = 15"])), control("AXButton", name, 460, 260, 170, 50)]
    (item,) = sh.read_items(tiles, W, H)
    assert [c for c, _ in item.choices] == ["2x + 1 = 11", "4x - 9 = 15"]


@pytest.mark.parametrize("o", [dict(sidebar=True), dict(tall=22), dict(dialog=True), dict(lag=3), dict(k=8, tall=8, last=True), dict(after="auto")], ids=str)
def test_radio_buttons_one_question_at_a_time(o):
    w = run(EACH, **{"role": "AXRadioButton", "big": False, "label": "", "after": "both", **o})
    assert judge(w, ALL, True) == ([], False, [0, 1, 2]), (w.log, w.said)


def test_are_you_sure_is_not_answered_when_they_said_not_to_submit():
    w = run(NOT_SENT, role="AXRadioButton", big=False, label="", after="both", dialog=True)
    assert not pressed(w, "submit") and not pressed(w, "sure")


# ---------------------------------------------------------------- the question in the page's own words
def test_the_titles_of_tabs_do_not_get_into_the_question():
    """At the side, in the same rows, and also when a title is a question or has the words of a choice."""
    r, area, whole = random.Random(4), (0, 100, 1400, 1100), 0
    titles = ["Google Gemini", "Question 3", "Question 9", "A recipe", "A", "C", "3/8", "Which town is on the coast?", "What is this?", "north", "Practice Exam 1", "A) 4", "True.", "Inbox (3)", "Submit"]
    for _ in range(1000):
        stem = r.choice([("A box holds 5 red and 3 blue marbles. What is the chance that it is blue?",), ("Read this first.", "Which word means the same?"), ("Which town is on the coast?",)])
        p = page(stem=stem, choices=r.choice([("3/8", "3/5", "5/8"), ("north", "south"), ("a small house", "a boat", "a car")]))
        said = [e["value"] for e in p if e["role"] == "AXStaticText"]
        tabs = [el(r.choice(titles), r.choice([10, 40, 60, 1200, 1290]), r.randint(110, 700), r.choice([0, 60, 110]), 16) for _ in range(r.randint(1, 8))]
        want, got = ex.plain_question(p, area, said), ex.plain_question(p + tabs, area, said)
        assert want and got in ("", want), (got, tabs)  # "": it is copied from the picture instead
        whole += got == want
    assert whole > 100


# ---------------------------------------------------------------- wordings
ASKS = [
    ("solve all the questions in this exam", ALL), ("do this whole quiz", ALL), ("solve this question and select the answer", 1), ("do the next four questions", 4),
    ("pick the right answer for every question", ALL), ("answer questions 2 to 5", 4),
]  # fmt: skip
NO = [
    "but don't submit", "but do not submit them", "without submitting anything", "but don't press submit", "and don't hit the submit button", "no submitting please", "but leave submitting to me", "and I'll submit it myself",
    "but let me submit", "but don't turn it in", "but wait before submitting", "and stop before you submit", "but do not click submit yet", "but hold off on submitting", "and never press submit", "but I want to submit it myself",
    "but don't send it in", "but skip the submit button", "and let me check before you submit", "but please dont submit", "but do not, I repeat, do not submit", "and ask me before submitting", "but I will submit",
    "but refrain from submitting", "but make sure not to submit", "but avoid submitting", "but you must not submit", "but you shouldn't submit", "but submit nothing", "but let me do the submitting", "but I'm the one who submits",
    "but submitting is my job", "but please no submission", "and leave it unsubmitted",
]  # fmt: skip
YES = ["and submit", "then submit it", "and press submit", "and hit submit when you're done", "and turn it in", "and check every answer", "and don't forget to submit", "and please submit", "and make sure to submit", "and submit when finished"]


@pytest.mark.parametrize(("asks", "n"), ASKS)
def test_every_way_to_say_no_submit(asks, n):
    """204 ways to say no and 60 ways to say yes."""
    assert [no for no in NO if ex.exam_request(f"{asks} {no}") != (n, False)] == []
    assert [yes for yes in YES if ex.exam_request(f"{asks} {yes}") != (n, True)] == []


NO_EXAM = [
    "open my homework folder", "when is my next exam", "remind me to study for the test tomorrow", "create a quiz about the French Revolution", "write 5 practice questions about photosynthesis", "make me a practice exam", "play the next video",
    "submit the form", "scroll down to the next question", "open the quiz app", "email my professor about the exam", "find a video on how to solve quadratic equations", "close the exam tab", "rename the file final exam to midterm",
    "move the exam window to the left", "answer the phone", "answer this email", "reply to every message", "select all the files in this folder", "pick a movie for tonight", "press submit", "next question", "solve 3x + 5 = 20",
    "ask Gemini what the weather is", "read the questions in this article to me", "copy the question", "how many questions are left", "did I pass the quiz", "delete the quiz file", "print this worksheet", "complete the sentence", "finish this email",
    "complete my profile", "run all the tests", "fix the failing test", "set a timer for the exam", "go back to question 3", "skip this question", "stop", "are you done with the quiz", "answer my question", "I have a question about my Mac",
    "check the answer key", "choose a random song", "do not solve the exam", "don't answer any questions", "don't do the quiz", "don't do the quiz with Gemini", "don't do the quiz, just close it", "never do my homework", "stop solving the exam",
    "I don't want you to solve this question", "did you solve this question?", "have you submitted the exam", "why did you submit the exam", "you didn't submit the last question", "you skipped question 3", "you picked the wrong answer",
]  # fmt: skip


def test_what_sounds_like_an_exam_and_is_none():
    assert [s for s in NO_EXAM if ex.exam_request(s) is not None] == []


ONLY_TELL = [
    "tell me the answer to this question but don't click it", "what's the right answer here, don't select anything", "read me the answer to this question, no clicks", "give me the answer to question 4 without clicking",
    "just say which choice is right for this question, do not pick it", "show me the answer to this question but don't mark anything", "tell me the answer for this problem, I'll click it myself", "what is the answer to this question? I will select it",
    "tell me the right choice for this question and let me pick it", "solve every question in this exam, don't touch anything", "do this question, don't press anything", "solve this question, I'll click it myself",
]  # fmt: skip


def test_the_answer_only_and_no_click():
    assert [s for s in ONLY_TELL if ex.exam_request(s) is not None or not ex.on_screen(s)] == []
    asked = "ask Gemini this question but don't click anything"
    assert ex.exam_request(asked) == (1, False) and ex.tells(asked) and ex.relay_to(asked) == "Gemini"
    assert ex.exam_request("use Gemini for all the questions but don't select anything") is None
    assert ex.exam_request("Solve all the questions but don't select anything until you've read them all") == (ALL, False)
    assert ex.exam_request("Do the quiz, don't click anything except the answers") == (ALL, False)
    assert ex.exam_request("Don't solve this question. Copy the question into Gemini, then select the answer that Gemini gives") == (1, False)


# ---------------------------------------------------------------- forms
@pytest.mark.parametrize("seed", range(4))
def test_made_up_forms(seed, monkeypatch):
    """Sixty forms each, of one to three pages: what is in them was given for that very field, and nothing is sent or agreed to."""
    for i in range(60):
        _, bad, said, *_ = one_form(random.Random(1000 * seed + i), monkeypatch.setattr)
        assert not bad, (i, bad, said)


@pytest.mark.parametrize(
    ("want", "names", "got"),
    [("Hispanic", ["Not Hispanic or Latino", "Other"], None), ("Hispanic", ["Not Hispanic or Latino", "Hispanic or Latino"], 1), ("veteran", ["I am not a veteran", "Decline"], None), ("disabled", ["Not disabled", "No answer"], None),
     ("Virginia", ["Washington", "West Virginia"], None), ("Virginia", ["Virginia", "West Virginia"], 0), ("United States", ["United States Minor Outlying Islands", "Uruguay"], None),
     ("United States", ["United States Minor Outlying Islands", "United States of America"], 1), ("not a veteran", ["I am a veteran", "I am not a veteran"], 1), ("Mobile", ["Home", "Mobile phone"], 1)],
)  # fmt: skip
def test_a_line_that_says_something_else_is_not_picked(want, names, got):
    assert forms.pick_option(want, names) == got


# ---------------------------------------------------------------- the code
def test_no_method_of_the_steps_hides_one_of_the_brain():
    """A new `_still_there` in steps.py was the Brain's own under another meaning, and every real exam would have failed."""
    own = [{n for n, f in vars(c).items() if inspect.isfunction(f) and not n.startswith("__")} for c in (loop.Brain, steps.Steps, sh.SheetSteps, forms.FormSteps)]
    assert not {n for a, b in itertools.combinations(own, 2) for n in a & b}
