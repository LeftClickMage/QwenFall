"""A solver that reads no pictures (gpt-oss) works from the 4B's text (brain/described.py, 21 December)."""

import asyncio
import copy
from types import SimpleNamespace

import pytest

from qwenfall.brain import described, exam, solver
from qwenfall.brain.described import Described, reads_a_plane
from qwenfall.config import Config
from qwenfall.types import Frame

FRAME = Frame(b"\xff\xd8", 1280, 800, 0.0)

# The 4B's own quick texts from the bench (shortened).
SLOPE = """Question 10
What is the slope of the line shown?
Graph: A Cartesian coordinate system with x-axis ranging from -3 to 4 and y-axis ranging from -4 to 8. A straight blue line passes through the origin (0,0) and the point (4,4).
A (1/2)
B (1)
ESTIMATED: no"""
WHICH = """Question 13
Which graph is the graph of y = x^2 - 4?
Graph A: a parabola opening upward, vertex at (0, 4), x-axis and y-axis shown.
Graph B: ...
ESTIMATED: no"""
CHAIN = """Question 32
If f(x) = (2x + 1)^5, what is f'(0)?
A 5
B 10
ESTIMATED: no"""
TABLE = """Question 6
Some values of a differentiable function f are given in the table.
x | 0 | 1 | 2
f(x) | 1 | 4 | 9
A 3
ESTIMATED: no"""


@pytest.mark.parametrize("text, closer", [(SLOPE, True), (WHICH, False), (CHAIN, False), (TABLE, False)])
def test_the_4b_thinks_only_for_a_coordinate_plane(text, closer):
    assert reads_a_plane(text) is closer


class Eyes:
    """The 4B: says `quick`, and `closer` when asked with thinking on."""

    def __init__(self, quick, closer="closer look"):
        self.quick, self.closer, self.think_off, self.asked = quick, closer, True, []

    async def stream(self, messages, *, images=(), max_tokens=800, **_):
        self.asked.append((self.think_off, max_tokens, len(images)))
        yield self.quick if self.think_off else self.closer


class Solver:
    def __init__(self, said="WHY: 2x+1 has slope 2.\nCHOICE: C\nTEXT: 2"):
        self.said, self.got, self.reasoning_effort = said, [], "low"

    async def stream(self, messages, *, images=(), max_tokens=800, **_):
        self.got.append((messages[-1].content, list(images)))
        yield self.said


def test_a_plane_is_described_again_with_thinking_and_the_rest_once():
    eyes = Eyes(SLOPE)
    assert asyncio.run(described.describe(eyes, FRAME)) == "closer look"
    assert [a[0] for a in eyes.asked] == [True, False] and eyes.asked[1][1] == described.CLOSER[0]
    eyes = Eyes(CHAIN)
    assert asyncio.run(described.describe(eyes, FRAME)) == CHAIN.rsplit("\n", 1)[0]  # ESTIMATED is left out
    assert len(eyes.asked) == 1 and eyes.think_off is True  # the 4B itself still does not think


def test_an_exam_question_goes_to_it_as_text():
    eyes, inner = Eyes(CHAIN), Solver()
    found = asyncio.run(exam.solve_choice(Described(inner, eyes), [FRAME], 30.0, 6000))
    assert found == ("C", "2", "2x+1 has slope 2.")
    prompt, images = inner.got[0]
    assert images == [] and "f'(0)" in prompt and "written out as text" in prompt and "MORE" in prompt


def test_a_screen_in_the_task_loop_is_written_out_for_it():
    from qwenfall.types import Message

    eyes, inner = Eyes("A page with 3x+2=11 on it"), Solver("answer x = 3")

    async def run():
        model = Described(inner, eyes)
        return [
            c
            async for c in model.stream(
                [Message("system", "rules"), Message("user", "solve the problem on my screen")], images=[FRAME]
            )
        ]

    assert asyncio.run(run()) == ["answer x = 3"]
    prompt, images = inner.got[0]
    assert images == [] and prompt.startswith("solve the problem on my screen") and "3x+2=11" in prompt


def test_it_is_the_solver_in_all_else():
    inner = Solver()
    model = Described(inner, Eyes(CHAIN))
    model.think_limit = 99
    assert inner.think_limit == 99 and model.reasoning_effort == "low"
    twin = copy.copy(model)
    assert twin.solver is not inner and twin.eyes is model.eyes and twin.describes


def ollama(monkeypatch, shown):
    class Client:
        async def get(self, url, **_):
            return SimpleNamespace(json=lambda: {"models": [{"name": n} for n in shown]})

        async def post(self, url, json, **_):
            return SimpleNamespace(json=lambda: shown[json["model"]])

    monkeypatch.setattr(solver, "client", lambda _: Client())


GPT_OSS = {"capabilities": ["completion", "tools", "thinking"], "thinking": {"values": ["low", "medium", "high"]}}
QWEN_27B = {
    "capabilities": ["completion", "vision", "tools", "thinking"],
    "thinking": {"values": [False, "low", "medium", "xhigh"]},
}


def test_gpt_oss_solves_at_its_lowest_level_with_the_4b_reading_for_it(monkeypatch):
    ollama(monkeypatch, {"gpt-oss:20b": GPT_OSS, "qwen3.8:27b-nvfp4": QWEN_27B})
    cfg = Config(solver="ollama:gpt-oss:20b,ollama:qwen3.8:27b-nvfp4")
    eyes = Eyes(CHAIN)
    made = asyncio.run(solver.make(cfg, eyes=eyes))
    assert isinstance(made, Described) and made.model == "gpt-oss:20b" and made.reasoning_effort == "low"
    assert made.eyes is eyes and made.think_off is False
    # Without the 4B to read for it, the next one there solves.
    big = asyncio.run(solver.make(cfg))
    assert not isinstance(big, Described) and big.model == "qwen3.8:27b-nvfp4" and big.reasoning_effort == "xhigh"
