"""The request, the pages, the writing and the note, with a stub for the brain's screen."""
import asyncio
from types import SimpleNamespace

import pytest

from qwenfall.brain import research_paper as rp
from qwenfall.brain.loop import Brain
from qwenfall.server import session as ses


def test_the_step_is_part_of_the_brain():
    assert issubclass(Brain, rp.PaperSteps) and Brain.paper is None


def check(monkeypatch, text, model="m", target=None):
    async def make(cfg, eyes=None):
        return model if cfg.solver == rp.SOLVER else "wrong"

    monkeypatch.setattr(ses.solver, "make", make)
    from qwenfall.config import Config

    b = SimpleNamespace(cfg=SimpleNamespace(guide=False, dry_run=False, max_turns=10, max_seconds=120.0), provider=SimpleNamespace(brief=True))
    s = SimpleNamespace(cfg=Config(), target_app=target, paper_model=None, label=lambda v: None)
    return asyncio.run(ses.Session.check_paper(s, b, text)), s, b


def test_the_request(monkeypatch):
    got, s, b = check(monkeypatch, "Generate a research paper on black holes in Word")
    assert got and s.paper_model == "m" and (b.paper.subject, b.paper.app) == ("black holes", "Word") and b.cfg.max_seconds == rp.PAPER_S
    assert not check(monkeypatch, "Open my research paper")[0] and not check(monkeypatch, "Research black holes")[0]
    with pytest.raises(rp.PaperError, match="ollama pull"):
        check(monkeypatch, "Generate a research paper on black holes", model=None)
    with pytest.raises(rp.PaperError, match="Private"):
        check(monkeypatch, "Generate a research paper on black holes", target="Safari")
