"""Problems go to a bigger model that thinks, everything else does not (brain/solver.py)."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from qwenfall.brain import RunResult, solver
from qwenfall.config import Config
from qwenfall.server.session import Session

SPEC = "ollama:qwen3.5:9b"


class Says:
    def __init__(self, word):
        self.word, self.asked = word, 0

    async def stream(self, messages, **_):
        self.asked += 1
        yield self.word


def is_problem(task, word="other"):
    model = Says(word)
    return asyncio.run(solver.is_problem(model, task)), model.asked


@pytest.mark.parametrize(
    "task",
    [
        "Solve problem 4 on my screen",
        "What's the answer to question 12?",
        "Write a python function that reverses a linked list",
        "What does the code on my screen print?",
        "Find the critical points of x^3 - 3xy + y^3",
    ],
)
def test_a_clear_problem_needs_no_check(task):
    assert is_problem(task) == (True, 0)


@pytest.mark.parametrize("task", ["Open youtube, look up mrbeast", "Scroll to problem 5", "Close the calculator"])
def test_acting_never_asks_for_the_solver(task):
    assert is_problem(task, "problem") == (False, 0)


def test_the_planners_model_decides_the_rest():
    assert is_problem("A ball is thrown up at 20 m/s. How high does it go?", "Problem") == (True, 1)
    assert is_problem("Who is the president of France?") == (False, 1)
    assert is_problem("Who is the president of France?", "") == (False, 1)


def plan(monkeypatch, task, cfg=None, there=True, revising=False, solved=False, fails=False):
    """(model that ran, max_tokens, whether it was dropped from memory after)"""
    released, bigger = [], Says("")

    async def make(cfg, eyes=None):
        return bigger if there else None

    async def release(cfg):
        released.append(cfg.solver)

    monkeypatch.setattr(solver, "make", make)
    monkeypatch.setattr(solver, "release", release)

    async def run():
        session = Session(cfg or Config(provider="ollama:qwen3.5:4b", decider="local", solver=SPEC))
        session.emit = AsyncMock()
        session.solved = solved
        t = session.tasks.add(task, activate=True)
        session.current = t.id
        b = session.brain(planning=True)
        b.revising = revising
        ran = []

        async def fake_run(_):
            ran.append((b.provider is bigger, b.cfg.max_tokens))
            if fails:
                raise RuntimeError("x")
            return RunResult("done", summary="answered")

        b.run = fake_run
        await session.plan(b, t)
        await session.close()
        return (*ran[0], released)

    return asyncio.run(run())


def test_a_problem_runs_on_the_solver_which_then_leaves_memory(monkeypatch):
    assert plan(monkeypatch, "Solve problem 4") == (True, solver.SOLVER_TOKENS, [SPEC])
    assert plan(monkeypatch, "Solve problem 4", fails=True)[2] == [SPEC]


def test_everything_else_stays_with_the_planner(monkeypatch):
    assert plan(monkeypatch, "Open Safari") == (False, Config().max_tokens, [])
    off = Config(provider="ollama:qwen3.5:4b", decider="local")
    assert plan(monkeypatch, "Solve problem 4", cfg=off)[0] is False


def test_the_planner_solves_when_the_solver_is_not_downloaded(monkeypatch):
    assert plan(monkeypatch, "Solve problem 4", there=False) == (False, Config().max_tokens, [])


def test_a_change_to_a_solved_answer_goes_to_the_solver_too(monkeypatch):
    assert plan(monkeypatch, "include the units", revising=True, solved=True)[0] is True
    assert plan(monkeypatch, "include the units", revising=True)[0] is False


def ollama(monkeypatch, names=()):
    sent = []

    class Client:
        async def get(self, url, **_):
            return SimpleNamespace(json=lambda: {"models": [{"name": n} for n in names]})

        async def post(self, url, json, **_):
            sent.append((url, json))

    monkeypatch.setattr(solver, "client", lambda _: Client())
    return sent


def test_it_thinks_and_the_planners_model_does_not(monkeypatch):
    ollama(monkeypatch, ["qwen3.5:9b"])
    cfg = Config(solver=SPEC)
    assert asyncio.run(solver.make(cfg)).think_off is False
    assert cfg.ollama_think("qwen3.5:4b") is False
    ollama(monkeypatch, ["qwen3.5:4b"])
    assert asyncio.run(solver.make(cfg)) is None


def test_only_the_solver_is_dropped_from_memory(monkeypatch):
    sent = ollama(monkeypatch, ["qwen3.5:9b"])  # loaded
    asyncio.run(solver.release(Config(provider=SPEC, solver=SPEC)))
    assert sent == []
    asyncio.run(solver.release(Config(provider="ollama:qwen3.5:4b", solver=SPEC)))
    assert sent == [("http://localhost:11434/api/generate", {"model": "qwen3.5:9b", "keep_alive": 0})]


@pytest.mark.parametrize("thinks, requests, said", [(3, 1, "a"), (9, 2, "b")])
def test_thinking_that_does_not_end_is_cut_short(monkeypatch, thinks, requests, said):
    from qwenfall.providers import openai_compatible
    from qwenfall.providers.base import Message

    sent = []

    async def sse(url, *, payload, **_):
        sent.append(payload)
        if payload.get("think") is not False:
            for _ in range(thinks):
                yield {"choices": [{"delta": {"reasoning": "hm"}}]}
            yield {"choices": [{"delta": {"content": "a"}}]}
        else:
            yield {"choices": [{"delta": {"content": "b"}}]}

    monkeypatch.setattr(openai_compatible, "sse_json", sse)
    model = openai_compatible.create("qwen3.5:9b", Config(ollama={"think": True}), vendor="ollama")
    model.think_limit = 5

    async def run():
        return [c async for c in model.stream([Message("user", "solve")], max_tokens=6000)]

    assert asyncio.run(run()) == [said] and len(sent) == requests


@pytest.mark.parametrize(
    "task, hurry",
    [
        ("Quickly, what is the integral of x^2 from 0 to 3?", True),
        ("solve problem 3 real quick", True),
        ("I need this fast: debug this function", True),
        ("Give me a quick answer to number 7", True),
        ("Solve problem 3", False),
        ("Explain the fast Fourier transform", False),
        ("What is the fastest route to a quick sort? Implement quicksort in C", False),
    ],
)
def test_a_request_in_a_hurry_stays_with_the_small_model(task, hurry):
    from qwenfall.brain.solver import in_a_hurry

    assert in_a_hurry(task) is hurry


def test_the_first_solver_there_solves_at_its_deepest_level(monkeypatch):
    # 17 December: qwen3.8:27b first, qwen3.5:9b when it is not downloaded.
    both = "ollama:qwen3.8:27b-nvfp4,ollama:qwen3.5:9b"
    levels = {"qwen3.8:27b-nvfp4": [False, "low", "medium", "xhigh"], "qwen3.5:9b": [False, True]}

    def offer(names):
        class Client:
            async def get(self, url, **_):
                return SimpleNamespace(json=lambda: {"models": [{"name": n} for n in names]})

            async def post(self, url, json, **_):
                return SimpleNamespace(json=lambda: {"thinking": {"values": levels[json["model"]]}})

        monkeypatch.setattr(solver, "client", lambda _: Client())

    offer(["qwen3.8:27b-nvfp4", "qwen3.5:9b"])
    big = asyncio.run(solver.make(Config(solver=both)))
    assert big.model == "qwen3.8:27b-nvfp4" and big.reasoning_effort == "xhigh"
    offer(["qwen3.5:9b"])
    small = asyncio.run(solver.make(Config(solver=both)))
    assert small.model == "qwen3.5:9b" and not small.reasoning_effort and small.think_off is False
    offer([])
    assert asyncio.run(solver.make(Config(solver=both))) is None


def test_a_solver_that_is_not_loaded_is_not_dropped(monkeypatch):
    sent = ollama(monkeypatch, ["qwen3.5:4b"])  # loaded: only the planner
    asyncio.run(
        solver.release(Config(provider="ollama:qwen3.5:4b", solver="ollama:qwen3.8:27b-nvfp4,ollama:qwen3.5:9b"))
    )
    assert sent == []
