"""21 December, 21:07 to 21:09, a question with five graphs, Gemini's window on
the right. "Solve this question on my screen and pick the answer": "I can't
find the question to solve", twice. Through Gemini: two of three screenshots
arrived, the first click had only brought Gemini's window forward."""

import asyncio
from io import BytesIO

import pytest
from PIL import Image, ImageDraw

from qwenfall.brain import exam as ex
from qwenfall.brain import steps
from qwenfall.types import Frame
from test_dec20_evening import Page, button

FIELD = dict(role="AXTextArea", title="", placeholder="Ask Gemini", x=1000, y=820, w=400, h=40, enabled=True)
GEMINI_FRONT = [[720, 0, 720, 900], [0, 0, 720, 900]]
EXAM_FRONT = GEMINI_FRONT[::-1]
PICK = "Solve this question on my screen and pick the answer."
LEFT = "Solve the math problem on the left side of my screen and select the answer."


# Which requests are one question to solve and select -------------------------
@pytest.mark.parametrize(
    "task",
    [
        PICK,
        LEFT,
        "Pick the right answer to this question",
        "Solve this problem and click on the right choice",
        "Solve question 5 and choose the correct option",
        "Answer the question on my screen and select it",
    ],
)
def test_solve_and_pick_is_one_question(task):
    assert ex.exam_request(task) == (1, False) and not ex.tells(task)


@pytest.mark.parametrize(
    "task",
    [
        "Solve this problem", "Solve the question on the left side of my screen.", "Solve this problem but don't select the answer", "Which answer should I pick for this question?",
        "Solve this problem without clicking the answer", "Solve this problem: 3x + 5 = 20 and pick the answer", "Pick the best answer for this email question", "Click the first problem", "Select the text of this question",
    ],
)  # fmt: skip
def test_these_are_not(task):
    assert ex.exam_request(task) is None


# Solved from the exam's window only -----------------------------------------
def shot(level=0, thumb=False, cursor=False, ring=False):
    im = Image.new("RGB", (1440, 900), (20, 20, 20))
    draw = ImageDraw.Draw(im)
    draw.rectangle((60, 300 - level, 600, 340 - level), fill=(200, 200, 200))
    if thumb:  # a dark picture on the dark chat
        draw.rectangle((1010, 760, 1074, 810), fill=(45, 45, 45))
    if cursor:
        draw.line((1010, 825, 1010, 850), fill=(255, 255, 255), width=2)
    if ring:
        draw.rectangle((990, 740, 1410, 870), outline=(255, 255, 255), width=1)
    b = BytesIO()
    im.save(b, "JPEG", quality=92)
    return Frame(b.getvalue(), 1440, 900, 1.0, seq=1)


def solving(monkeypatch, task, controls, found=("B", "B. 14", "2 * 7")):
    looked = []

    async def solve(_model, shots, _seconds, _tokens, text=""):
        looked.append([(f.width, f.height) for f in shots])
        return found

    async def number(*_a):
        return 5

    monkeypatch.setattr(ex, "solve_choice", solve)
    monkeypatch.setattr(ex, "question_number", number)
    page = Page(task, controls=controls)
    page.frame, page.solver, page.exam_left = shot(), object(), None
    page._leads = lambda: True
    page.app_windows = lambda: GEMINI_FRONT
    return page, looked


CHOICES = [button("A", 60, 300, 40, 40), button("B", 60, 500, 40, 40)]
SUBMIT = button("Submit", 600, 800)


@pytest.mark.parametrize("chat", [[FIELD], []])  # the chat's field, else the side that the user names
def test_the_solver_sees_the_exam_and_the_choice_is_clicked(monkeypatch, chat):
    page, looked = solving(monkeypatch, LEFT, [*chat, *CHOICES, SUBMIT])
    line = asyncio.run(page._work_exam(page.frame, 1))
    assert looked == [[(720, 900)]]
    assert line == 'click 56 578 "choice B"\nwait 700\nclick 56 578 "choice B"'  # Gemini's window was in front


def test_five_graphs_are_all_read_first_then_back_to_the_top(monkeypatch):
    graphs = [button("A", 60, 300, 40, 40), button("B", 60, 660, 40, 40)]  # no room for a third
    page, looked = solving(monkeypatch, PICK, [FIELD, *graphs, button("Expand Navigation", 200, 200)])
    assert asyncio.run(page._work_exam(page.frame, 1)) == "scroll 250 500 0 800" and looked == []
    page.frame, page.shown = shot(200), [FIELD, button("D", 60, 300, 40, 40), button("E", 60, 500, 40, 40), SUBMIT]
    assert asyncio.run(page._work_exam(page.frame, 2)) == "scroll 250 500 0 -800" and looked == [[(720, 900)] * 2]
    page.shown = [FIELD, *CHOICES]
    assert asyncio.run(page._work_exam(page.frame, 3)).startswith("click 56 578")


def test_no_question_with_choices_open_it_is_answered_in_words(monkeypatch):
    page, _ = solving(monkeypatch, LEFT, [FIELD])

    async def none(*_a):
        return None

    async def shown(solver, shots, _task):
        assert solver is page.solver and [(f.width, f.height) for f in shots] == [(720, 900)]
        return "12"

    monkeypatch.setattr(ex, "question_number", none)
    monkeypatch.setattr(ex, "solve_shown", shown)
    page.solver, page._problem_shots = type("Solver", (), {"describes": True})(), []
    assert asyncio.run(page._work_exam(page.frame, 1)) == ""
    assert asyncio.run(page._solve_shown(page.frame, 1)) == 'answer "12"\ndone "answered"'


def test_the_report_reads_well():
    e = ex.Exam(
        1,
        False,
        done=[
            (5, "B", "Graph B as described above.", "", r"The curves of \(\cos x\) are \(\cos x = \frac{1}{2}\)."),
            (7, "B", "B 1.4 cm^2.", "", "It costs $5 or $6."),
        ],
    )
    assert (
        ex.report(e)
        == "Question 5: B.\nThe curves of cos x are cos x = (1)/(2).\n\nQuestion 7: B, 1.4 cm^2.\nIt costs $5 or $6."
    )


# The pictures for Gemini -----------------------------------------------------
def pasting(monkeypatch, windows, controls=()):
    async def copy(*_a, **_kw):
        return "Choose the correct contour map: A) [picture] B) [picture]"

    monkeypatch.setattr(ex, "copy_question", copy)
    page = Page("Solve every question using Gemini on the right", controls=[FIELD, *controls, SUBMIT])
    page.frame, page.app_windows = shot(), lambda: windows
    e = ex.Exam(12, True, number=5, via="Gemini")
    return page, e, asyncio.run(page._exam_relay(e, page.frame)).split("\n")


CLICK = 'click 833 933 "Ask Gemini"'


def test_the_chats_window_is_brought_forward_first(monkeypatch):
    assert pasting(monkeypatch, EXAM_FRONT)[2] == [
        "copy 0 0 500 1000",
        CLICK,
        "wait 700",
        CLICK,
        "press cmd+v",
        "wait 2500",
    ]
    assert pasting(monkeypatch, GEMINI_FRONT)[2] == [
        "copy 0 0 500 1000",
        CLICK,
        "press cmd+v",
        "wait 2500",
    ]  # one is enough


def test_text_alone_also_needs_the_window_in_front(monkeypatch):
    page = Page("Solve every question using Gemini on the right", controls=[FIELD])
    page.app_windows = lambda: EXAM_FRONT
    assert page._into_chat(ex.Exam(1, False, via="Gemini"), (1200, 840), page.frame) == f"{CLICK}\nwait 700\n{CLICK}"


def test_a_picture_that_did_not_arrive_is_pasted_once_more(monkeypatch):
    page, e, _ = pasting(monkeypatch, EXAM_FRONT)
    page.app_windows = lambda: GEMINI_FRONT
    page.frame = shot(cursor=True, ring=True)
    again = asyncio.run(page._exam_picture(e, page.frame)).split("\n")
    assert again == ["copy 0 0 500 1000", CLICK, "wait 700", CLICK, "press cmd+v", "wait 2500"] and e.pictures == 1
    page.frame = shot(cursor=True, ring=True, thumb=True)
    lines = asyncio.run(page._exam_picture(e, page.frame)).split("\n")
    assert lines[1].startswith("type ") and lines[2] == "press return" and e.pictures == 1


def test_never_a_third_time(monkeypatch):
    page, e, _ = pasting(monkeypatch, GEMINI_FRONT)
    asyncio.run(page._exam_picture(e, page.frame))
    assert asyncio.run(page._exam_picture(e, page.frame)).endswith("press return")


@pytest.mark.parametrize("sign", ["picture", "field", "control"])
def test_how_an_arrived_picture_is_told(monkeypatch, sign):
    page, e, _ = pasting(monkeypatch, GEMINI_FRONT)
    if sign == "picture":
        page.frame = shot(thumb=True)
    elif sign == "field":
        page.shown = [dict(FIELD, y=783), SUBMIT]
    else:
        page.shown = [FIELD, SUBMIT, button("Remove file", 1060, 760, 20, 20)]
    assert asyncio.run(page._exam_picture(e, page.frame)).endswith("press return")


def test_steps_uses_the_side_only_without_a_chat():
    page = Page(LEFT)
    page.app_windows = lambda: GEMINI_FRONT
    assert asyncio.run(page._exam_area(ex.Exam(1, False), page.frame)) == (0, 0, 720, 900)
    assert asyncio.run(page._exam_area(ex.Exam(1, False, via="Gemini"), page.frame)) is None
    assert steps.EXAM_SCREENS >= 3


@pytest.mark.parametrize("arrives", [True, False])
def test_the_pictures_through_the_command_loop(monkeypatch, arrives):
    """The guard against a small model's repeated clicks dropped the second
    click: "Solve this problem" has no "every" or "next" that allows it."""
    from test_brain import _live
    from test_server import as_brain_host

    as_brain_host(monkeypatch, "macos")

    async def copy(*_a, **_kw):
        return "Choose the correct contour map: A) [picture] B) [picture]"

    monkeypatch.setattr(ex, "copy_problem", copy)
    monkeypatch.setattr(ex, "shows_more", lambda *_a: arrives)
    task = "Solve the math problem on the left side of my screen using Gemini on the right."
    brain, provider, _, _ = _live(
        'done "x"\n',
        early_done_threshold=None,
        verify_done=False,
        platform="macos",
        coordinate_space="norm1000",
        draw=True,
        max_seconds=60,
    )
    provider.brief, brain.eyes, brain.frontmost_app = True, object(), lambda: "Safari"
    w, h = brain.ring.newest().width, brain.ring.newest().height
    brain.app_windows = lambda: [[0, 0, w // 2, h], [w // 2, 0, w // 2, h]]
    execute, ran = brain.executor.execute, []

    async def does(cmd, frame):
        ran.append(cmd.verb)
        old = brain.ring.newest()
        brain.ring.push(Frame(old.jpeg, old.width, old.height, brain.clock.now(), changed=True), seq=old.seq + 1)
        return await execute(cmd, frame)

    async def at_right(*_a):
        return round(w * 0.75), round(h * 0.8)

    async def text():
        return ["Choose the correct contour map:" + ex.tell_line(task, True), "Final answer: B"], []

    monkeypatch.setattr(steps, "find", at_right)
    brain.executor.execute, brain.page_text = does, text
    result = asyncio.run(brain.run(task))
    paste = ["copy", "click", "wait", "click", "press", "wait"]
    assert [v for v in ran if v not in ("answer", "done")] == paste * (1 if arrives else 2) + [
        "click",
        "wait",
        "click",
        "type",
        "press",
    ]
    assert result.status == "done" and brain.answer == "Gemini's answer: B"
