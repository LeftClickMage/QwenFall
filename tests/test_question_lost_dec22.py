"""22 December, 22:36: Gemini's new start page kept nothing of the question typed into it. The same question was to go
again, twice; the guard against typing a text twice held it back, Return went into an empty field, and each time 47
seconds passed. "Gemini gave no answer I could read" was said about a question that it never got."""

import asyncio
import time

import pytest

from qwenfall.commands import parse_line
from qwenfall.brain import exam as ex
from qwenfall.brain import steps
from qwenfall.brain.loop import Brain, Typed
from test_dec20_evening import Page

ASKED = "Question 1 Compute the following integral using the geometric interpretation. A) 4 B) 2 C) 1"
FIELD = dict(role="AXTextArea", title="Enter a prompt for Gemini", value="\n", x=1000, y=820, w=400, h=40, enabled=True)
START = ["Gemini", "Try your new agent", "Let's get started"]


class Chat(Page):
    """Gemini, which keeps the text only from the `deaf`-th time on, and sends it from the `slow`-th Return on."""

    def __init__(self, monkeypatch, deaf=0, slow=0):
        super().__init__("Solve every question using Gemini on the right", controls=[FIELD])
        self.deaf, self.slow, self.texts, self.typed, self.turn = deaf, slow, list(START), 0, 1
        self.app_windows = lambda: [[720, 0, 720, 900], [0, 0, 720, 900]]
        self._prev_actions, self._repeat_streak, self._dead_spots, self._retyped, self._typed_too_early, self._missed = [], 0, [], False, [], []
        self.page_text = self.read
        self.naps = 0

        async def nap(_seconds):
            self.naps += 1

        monkeypatch.setattr(steps.asyncio, "sleep", nap)

    async def read(self):
        return list(self.texts), []

    def do(self, lines):
        """As the brain runs them, with its guard against typing the same again."""
        self._turn_no, held = self.turn, []
        for line in lines.split("\n"):
            cmd = parse_line(line)
            if cmd.verb == "type" and Brain._types_again(self, cmd):
                held.append(line)
                continue
            self._ran.append(cmd)
            if cmd.verb == "type":
                self._typed.append(Typed(cmd, self.turn, len(self._ran) - 1, self.ring.changes))
                self.typed += 1
                if self.typed > self.deaf:
                    self.shown = [dict(FIELD, value=cmd.args["text"][:120])]
            elif line == "press return" and self.shown[0]["value"].strip():
                self.slow -= 1
                if self.slow < 0:
                    self.texts, self.shown = [ASKED + ex.ASK_LINE, "Final answer: B"], [FIELD]
            self.ring.changes += 1
        self.turn += 1
        self._prev_actions = [c.as_written for c in self._ran]
        return held

    _still_there = Brain._still_there
    _typed_early = Brain._typed_early


def solve(page):
    e = ex.Exam(12, True, number=1, via="Gemini", asked=ASKED, stage="wait", waited=time.monotonic(), field=(1200, 840))
    held = page.do(f"click 833 933\n{asyncio.run(page._exam_ask(e, page.frame))}")
    for _ in range(8):
        lines = asyncio.run(getattr(page, f"_exam_{e.stage}")(e, page.frame))
        if e.stage in ("choose", "over"):
            return e, held, lines
        if lines:
            held += page.do(lines)
    raise AssertionError("never came to an end")


@pytest.mark.parametrize("deaf, looks", [(0, 3), (1, 8), (2, 12)])
def test_a_question_that_got_lost_is_typed_again_at_once(monkeypatch, deaf, looks):
    page = Chat(monkeypatch, deaf=deaf)
    e, held, _ = solve(page)
    assert (e.letter, page.typed, held) == ("B", deaf + 1, [])
    assert page.naps <= looks  # 1.5 s each: not 47 s


def test_return_is_pressed_again_when_the_text_still_stands_there(monkeypatch):
    page = Chat(monkeypatch, slow=1)
    e, _, _ = solve(page)
    assert (e.letter, page.typed, e.returns) == ("B", 1, 1)


def test_a_chat_that_never_takes_it_is_told_as_it_is(monkeypatch):
    page = Chat(monkeypatch, deaf=99)
    e, _, lines = solve(page)
    assert "did not get into Gemini" in lines and "no answer" not in lines and page.typed == steps.CHAT_ASKS


def test_without_a_field_in_the_list_the_text_of_the_window_tells(monkeypatch):
    page = Chat(monkeypatch)
    page.shown = []
    page.texts = [ASKED + ex.ASK_LINE, "Final answer: B"]
    e = ex.Exam(12, True, number=1, via="Gemini", asked=ASKED, stage="wait", waited=time.monotonic())
    assert asyncio.run(page._exam_wait(e, page.frame)) is None and e.letter == "B"
