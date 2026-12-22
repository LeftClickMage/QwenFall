"""21 December, 20:19: "Solve this problem using Gemini on the right." clicked at
round spots for five minutes. The owner: put the question into Gemini, press
Return, and show the answer in the bubble at the top right."""

import asyncio
import time

import pytest

from qwenfall.brain import exam as ex
from qwenfall.brain import steps
from test_dec20_evening import Page, button
from test_gemini_exam_dec21 import gemini

FIELD = dict(role="AXTextArea", title="", placeholder="Ask Gemini", x=1000, y=820, w=400, h=40, enabled=True)
TWO_WINDOWS = [[720, 0, 720, 900], [0, 0, 720, 900]]
Q = "The error is at most 0.1 cm each. Estimate the maximum error in the area. A) 5 cm^2 B) 1.4 cm^2 C) 0.5 cm^2"
OPEN = "A ball is thrown up at 20 m/s. How high does it go?"
TASK = "Solve this problem using Gemini on the right."


@pytest.mark.parametrize(
    "task",
    [
        TASK,
        "Solve this using Gemini",
        "Ask Gemini this question",
        "Put this question into Gemini, hit enter, and give me the answer",
        "Put the question into Gemini on the right and press enter, then tell me the answer",
        "Can you solve question 5 with Gemini?",
        "Give Gemini this math problem and tell me what it says",
        "Explain this problem using ChatGPT",
    ],
)
def test_one_problem_for_the_chat_is_told(task):
    assert ex.tells(task) and ex.exam_request(task) == (1, False)


@pytest.mark.parametrize(
    ("task", "asked"),
    [
        ("Solve this problem using Gemini on the right and select the answer.", (1, False)),
        ("Solve this problem using Gemini, select the answer and press submit.", (1, True)),
        ("Use Gemini on the right to solve every question on this exam and press submit", (float("inf"), True)),
        ("Solve this problem", None),
        ("Solve this problem without Gemini", None),
        ("Ask Gemini about the problem with my car", None),
        ("Open Gemini", None),
        ("Write an email with Gemini about this problem", None),
    ],
)
def test_the_others_stay_as_they_were(task, asked):
    assert not ex.tells(task) and ex.exam_request(task) == asked


@pytest.mark.parametrize(
    ("reply", "said"),
    [
        (["Final answer: B", "Gemini is AI and can make mistakes."], "B"),
        (["The height is 20^2/(2*9.8).", "Final answer: 20.4 m", "Fast"], "20.4 m"),
        (["Final answer:", "x = 3", "Gemini can make mistakes"], "x = 3"),
        (["Final answer: x =", "3", "Fast"], "x = 3"),
        (["Final answer: 4", "No, wait.", "**Final answer: 5**"], "5"),
        (["Thinking"], ""),
        (["Final answer: <the answer, in plain text without LaTeX>"], ""),
    ],
)
def test_what_the_final_line_says(reply, said):
    assert ex.told(["Final answer: old", OPEN + ex.tell_line(TASK, False), *reply], OPEN) == said


@pytest.mark.parametrize(
    ("copied", "letter", "shown"),
    [
        (Q, "B", "Gemini's answer: B) 1.4 cm^2"),
        (Q, "(C) 0.5 cm^2", "Gemini's answer: C) 0.5 cm^2"),
        (OPEN, "20.4 m", "Gemini's answer: 20.4 m"),
        ("Which map? A) [picture] B) [picture]", "B", "Gemini's answer: B"),
    ],
)
def test_the_bubble(copied, letter, shown):
    assert ex.shown_answer(ex.Exam(1, False, via="Gemini", tell=True, copied=copied, letter=letter)) == shown


def telling(monkeypatch, copied, controls=(), task=TASK):
    async def copy(_provider, _frame, said, seconds=120.0):
        assert said == task
        return copied

    monkeypatch.setattr(ex, "copy_problem", copy)
    page = Page(task, controls=[FIELD, *controls])
    page.app_windows = lambda: TWO_WINDOWS
    return page


def test_the_question_goes_in_and_return_is_pressed(monkeypatch):
    page = telling(monkeypatch, OPEN, [button("Submit", 600, 800)])
    lines = asyncio.run(page._work_exam(page.frame, 1)).split("\n")
    assert lines[0].startswith("click ") and lines[2] == "press return" and len(lines) == 3
    assert lines[1] == f'type "{OPEN}{ex.tell_line(TASK, False)}"' and "nothing else" in lines[1]
    assert page._exam.tell and page._exam.stage == "wait"


def test_asked_to_explain_the_chat_explains(monkeypatch):
    assert "explain it" in ex.tell_line("Explain this problem using Gemini", True)


def test_a_worksheet_is_not_scrolled_through(monkeypatch):
    others = [button(f"Problem {i}", 100, 200 + 50 * i) for i in range(4)]
    page = telling(monkeypatch, "Find the slope of the line in the graph.", others)
    lines = asyncio.run(page._work_exam(page.frame, 1)).split("\n")
    assert lines[0].startswith("copy ") and lines[-1] == "wait 2500"
    lines = asyncio.run(page._work_exam(page.frame, 2)).split("\n")
    assert not any(line.startswith("scroll") for line in lines) and lines[-1] == "press return"


def test_the_answer_goes_into_the_bubble_and_nothing_is_clicked(monkeypatch):
    q = Q + ex.tell_line(TASK, True)
    page, _ = gemini(monkeypatch, [([q, "Final answer: B"], ["Stop response"]), *[([q, "Final answer: B"], [])] * 3])
    e = ex.Exam(1, False, via="Gemini", tell=True, copied=Q, asked=Q, stage="wait", waited=time.monotonic())
    assert asyncio.run(page._exam_wait(e, page.frame)) == 'answer "Gemini\'s answer: B) 1.4 cm^2"\ndone "answered"'
    assert e.stage == "over"


def test_no_answer_says_so(monkeypatch):
    monkeypatch.setattr(steps, "CHAT_STILL_S", 0.0)
    page, _ = gemini(monkeypatch, [([Q], [])])
    e = ex.Exam(1, False, via="Gemini", tell=True, copied=Q, asked=Q, stage="wait", waited=time.monotonic(), asks=2)
    assert asyncio.run(page._exam_wait(e, page.frame)) == 'say "Gemini gave no answer I could read."'


def test_the_whole_run(monkeypatch):
    """Through the command loop: what runs, and what the user reads."""
    from test_brain import _live
    from test_server import as_brain_host

    from qwenfall.types import Frame

    as_brain_host(monkeypatch, "macos")

    async def copy(*_a, **_kw):
        return Q

    async def at(*_a):
        return 500, 380

    monkeypatch.setattr(ex, "copy_problem", copy)
    monkeypatch.setattr(steps, "find", at)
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
    execute, ran = brain.executor.execute, []

    async def does(cmd, frame):
        ran.append(cmd.verb)
        old = brain.ring.newest()
        brain.ring.push(Frame(old.jpeg, old.width, old.height, brain.clock.now(), changed=True), seq=old.seq + 1)
        return await execute(cmd, frame)

    async def text():
        return [Q + ex.tell_line(TASK, True), "Final answer: B"], []

    brain.executor.execute, brain.page_text = does, text
    result = asyncio.run(brain.run(TASK))
    assert result.status == "done" and brain.answer == "Gemini's answer: B) 1.4 cm^2" and not provider.calls
    assert [v for v in ran if v not in ("answer", "done")] == ["click", "wait", "click", "type", "press"]


# 20:27: "Solve the question on the left side of my screen" -------------------
LEFT = "Solve the question on the left side of my screen."


@pytest.mark.parametrize(
    ("task", "shown"),
    [
        (LEFT, True),
        ("Solve this problem", True),
        ("Can you answer the question on my screen?", True),
        ("Solve this problem and show me every step", True),
        ("Solve this problem: 3x + 5 = 20", False),  # it is in the request
        ("Solve 3x + 5 = 20", False),
        ("What's the integral of x^2 in this question?", False),
        (TASK, False),  # Gemini's
        ("Solve this problem and select the answer", False),
        ("Solve every question on this page", False),
        ("What problems does my car have?", False),
    ],
)
def test_a_problem_that_is_on_the_screen(task, shown):
    assert ex.on_screen(task) is shown


class Solver:
    """gpt-oss, with the 4B reading the screen for it."""

    describes, brief = True, False

    def __init__(self, *replies):
        self.replies, self.asked, self.shots = list(replies), [], []

    async def text_of(self, shots, prompt):
        assert "Never make any up" in prompt
        self.shots.append([(f.width, f.height) for f in shots])
        return "The error is at most 0.1 cm."

    async def stream(self, messages, **_kw):
        self.asked.append(messages[-1].content)
        yield self.replies.pop(0)


def solving(monkeypatch, *replies, task=LEFT, controls=(FIELD,)):
    monkeypatch.setattr(ex, "moved", lambda *_a: True)
    page = Page(task, controls=controls)
    page.provider, page._problem_shots = Solver(*replies), []
    page.app_windows = lambda: TWO_WINDOWS
    return page


def test_it_is_solved_and_answered_without_a_click(monkeypatch):
    page = solving(monkeypatch, "ANSWER: B) 1.4 cm^2\nWHY: dA = y dx + x dy = 1.4.")
    line = asyncio.run(page._solve_shown(page.frame, 1))
    assert (
        line == 'answer "B) 1.4 cm^2\\ndA = y dx + x dy = 1.4."\ndone "answered"'
        and LEFT[:-1] in page.provider.asked[0]
    )


def test_a_problem_that_goes_on_below(monkeypatch):
    page = solving(monkeypatch, "MORE", "ANSWER: 12\nWHY: The product rule.")
    assert asyncio.run(page._solve_shown(page.frame, 1)) == "scroll 250 500 0 800"
    lines = asyncio.run(page._solve_shown(page.frame, 2)).split("\n")
    assert (
        lines[0] == "scroll 250 500 0 -800" and lines[1].startswith('answer "12') and len(page.provider.shots[1]) == 2
    )


def test_choices_below_the_screen_are_read_before_solving(monkeypatch):
    up = [button("A", 60, 300, 40, 40), button("B", 60, 850, 40, 40), button("Expand Navigation", 200, 200)]
    page = solving(monkeypatch, "ANSWER: B", controls=[FIELD, *up])
    assert asyncio.run(page._solve_shown(page.frame, 1)) == "scroll 250 500 0 800" and page.provider.asked == []
    page.shown = [FIELD, button("D", 60, 300, 40, 40), button("E", 60, 600, 40, 40), button("Submit", 600, 800)]
    assert 'answer "B"' in asyncio.run(page._solve_shown(page.frame, 2)) and len(page.provider.shots[0]) == 2


def test_at_the_end_of_the_page_it_solves_with_what_it_has(monkeypatch):
    up = [button("A", 60, 300, 40, 40), button("B", 60, 850, 40, 40), button("Expand Navigation", 200, 200)]
    page = solving(monkeypatch, "ANSWER: B", controls=[FIELD, *up])
    asyncio.run(page._solve_shown(page.frame, 1))
    monkeypatch.setattr(ex, "moved", lambda *_a: False)

    async def wait_for(*_a):
        await asyncio.sleep(0)

    page.ring.wait_for = wait_for
    lines = asyncio.run(page._solve_shown(page.frame, 2)).split("\n")
    assert lines[1] == 'answer "B"' and len(page.provider.shots[0]) == 1


def test_no_answer_is_said(monkeypatch):
    page = solving(monkeypatch, "I am not sure.")
    assert "could not solve the problem" in asyncio.run(page._solve_shown(page.frame, 1))


def test_other_models_and_other_requests_go_on_as_before(monkeypatch):
    page = solving(monkeypatch, "ANSWER: 1", task="Solve this problem: 3x + 5 = 20")
    assert asyncio.run(page._solve_shown(page.frame, 1)) == ""
    page = solving(monkeypatch, "ANSWER: 1")
    page.provider.describes = False
    assert asyncio.run(page._solve_shown(page.frame, 1)) == ""
    page.provider.describes = True
    assert asyncio.run(page._solve_shown(page.frame, 2)) == ""  # only at the start


def test_the_window_on_the_side_that_was_named(monkeypatch):
    page = solving(monkeypatch, controls=[])
    page.app_windows = lambda: [[700, 0, 740, 900], [-10, 0, 700, 900]]
    assert asyncio.run(page._problem_area(page.frame)) == (0, 0, 690, 900)
    page.task = "Solve the question on the right side of my screen"
    assert asyncio.run(page._problem_area(page.frame)) == (700, 0, 740, 900)
    page.task = "Solve this problem"
    assert asyncio.run(page._problem_area(page.frame)) is None


def test_choosing_among_graphs_needs_no_closer_look():
    from qwenfall.brain.described import reads_a_plane

    assert not reads_a_plane("Choose the correct contour map. A) curves over the x-axis")
    assert reads_a_plane("Find the maxima of the function. The graph has an x-axis from -5 to 5")


# gpt-oss calls a tool of its own ---------------------------------------------
TOOL = {"error": {"message": "error parsing tool call: invalid character '}' after array element"}}


def text(words):
    return {"choices": [{"delta": {"content": words}}]}


@pytest.mark.parametrize(
    ("replies", "said", "calls"),
    [
        ([[TOOL], [text("4")]], "4", 2),
        ([[{"choices": [{"delta": {"tool_calls": [{"function": {"name": "container.exec"}}]}}]}], [text("4")]], "4", 2),
        ([[text("4")]], "4", 1),
        ([[]], "", 1),  # an empty reply without a tool call is not asked again
    ],
)
def test_a_tool_call_is_asked_again(monkeypatch, replies, said, calls):
    from qwenfall.providers import openai_compatible as oc
    from qwenfall.types import Message

    sent = []

    async def sse(_url, *, payload, **_kw):
        sent.append(payload["messages"])
        for ev in replies[len(sent) - 1]:
            yield ev

    monkeypatch.setattr(oc, "sse_json", sse)

    async def run():
        model = oc.OpenAICompatibleProvider("gpt-oss:20b", None, "http://localhost:11434/v1", vendor="ollama")
        return "".join([c async for c in model.stream([Message("user", "2+2")])])

    assert asyncio.run(run()) == said and len(sent) == calls
    assert (sent[-1][0]["content"] == oc.NO_TOOLS) is (calls > 1)


def test_other_errors_and_a_third_tool_call_are_raised(monkeypatch):
    from qwenfall.providers import openai_compatible as oc
    from qwenfall.types import Message

    calls = []

    def failing(error):
        async def sse(_url, **_kw):
            calls.append(1)
            yield error

        monkeypatch.setattr(oc, "sse_json", sse)

    async def run():
        model = oc.OpenAICompatibleProvider("gpt-oss:20b", None, "http://localhost:11434/v1", vendor="ollama")
        return [c async for c in model.stream([Message("user", "2+2")])]

    failing(TOOL)
    with pytest.raises(oc.ProviderError):
        asyncio.run(run())
    assert len(calls) == 1 + oc.TOOL_RETRIES
    calls.clear()
    failing({"error": {"message": "model not found"}})
    with pytest.raises(oc.ProviderError):
        asyncio.run(run())
    assert len(calls) == 1


@pytest.mark.parametrize(
    ("first", "thought"), [("Choose the correct contour map.", 0), ("Find the maxima of the function in the graph.", 2)]
)
def test_only_graphs_that_are_read_off_get_a_closer_look_on_every_screen(monkeypatch, first, thought):
    from types import SimpleNamespace

    from qwenfall.brain import described

    texts, closer = iter([f"{first} The x-axis goes to 5.", "B) A curve over the x-axis."]), []

    async def ask(eyes, _prompt, _frame, *_a, **_kw):
        if eyes.think_off:
            return next(texts)
        closer.append(1)
        return "closer"

    monkeypatch.setattr(described, "_ask", ask)
    model = described.Described(SimpleNamespace(), SimpleNamespace(think_off=True))
    text = asyncio.run(model.text_of([1, 2]))
    assert len(closer) == thought and text.startswith("Screen 1")
