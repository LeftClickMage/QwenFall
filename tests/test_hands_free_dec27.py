"""Blue means hands off: the bubble is clear again as soon as a task presses nothing more (the owner, 27 December)."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from tantis.brain.stages import Stages
from tantis.brain.steps import Steps
from test_autopilot import drive, planner
from test_server import ack, send


def seen(monkeypatch, script, writes=None):
    """What the app is told, in order: "?" for the question before Autopilot, "free" for the mouse back, lines and labels."""
    planner(monkeypatch, script)

    async def go():
        out = []
        async with drive() as (ws, s):
            s.confirmations, s.cfg.provider = False, "openrouter:test/planner"
            if writes is not None:
                async def paper(b, _task):
                    b.paper = SimpleNamespace(kind="report")
                    return True

                async def finish(_work, _model, _today, _stopping, progress):
                    out.append(f"autopilot {s.autopilot}")
                    for words in writes:
                        await progress(words)
                    return "The report is in Word."

                s.check_paper = paper
                monkeypatch.setattr("tantis.server.session.research_paper.finish", finish)
            await send(ws, "input.text.append", text="do the thing")
            async with asyncio.timeout(8):
                while True:
                    e = json.loads(await ws.recv())
                    kind, data = e["type"], e["data"]
                    if kind == "computer.commands":
                        for c in data["cmds"]:
                            out.append(c["line"])
                            await ack(ws, c)
                    elif kind == "confirm.request":
                        out.append("?")
                        await send(ws, "confirm.reply", confirm_id=data["confirm_id"], approved=True)
                    elif kind == "computer.label.updated":
                        out.append("free" if data.get("hands_free") else data["label"])
                        if data["label"] == "Listening":
                            return out

    return asyncio.run(go())


def test_the_mouse_is_the_users_while_a_report_is_written(monkeypatch):
    out = seen(monkeypatch, 'click 10 10\ndone "read"\n', ["Planning the report", "Writing the key findings"])
    at = [out.index(x) for x in ("?", "click 10 10", "free", "Planning the report", "Writing the key findings", "Listening")]
    assert at == sorted(at) and out.count("free") == 1 and "autopilot False" in out
    assert not any(x.startswith(("click", "press", "type")) for x in out[out.index("free") :])


def test_every_task_gives_it_back(monkeypatch):
    out = seen(monkeypatch, 'click 10 10\ndone "ok"\n')
    assert out.index("click 10 10") < out.index("free") < out.index("Listening")


@pytest.mark.parametrize(("task", "free"), [
    ("Research black holes and give me a summary", True),
    ("What does this video say about lenses?", True),
    ("Look up the best places in Colorado and put a summary in a new note", False),  # it is typed afterwards
    ("Find out what his 2025 film is, and then pull it up on YouTube", False),
])  # fmt: skip
def test_not_before_the_last_press(task, free):
    told = []

    async def hands_free():
        told.append(True)

    brain = SimpleNamespace(task=task, hands_free=hands_free, cfg=None)
    brain._hands_off = lambda: Stages._hands_off(brain)
    asyncio.run(Steps._answers_only(brain))
    assert bool(told) is free
