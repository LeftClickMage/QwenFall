"""Where a wrong step hurts somebody, nothing is answered from memory (brain/careful_asks.py)."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_hidden_lookup_dec28 import Says, brain, looked_for, session

from tantis.brain import careful_asks, lookup

ROWS = [json.loads(line) for line in (Path(__file__).parent / "data/careful_wordings_dec28.jsonl").read_text().splitlines()]


@pytest.mark.parametrize(
    "said",
    ["what do I do if someone is choking", "how do I put out a grease fire", "how do I thaw a frozen turkey", "how do I treat heat stroke", "can I mix bleach and vinegar",
     "how do I replace a light switch", "how much ibuprofen can I take", "is it bad if my dog ate grapes", "what should I do in an earthquake", "what do I do if there's a fire in my kitchen"],
)  # fmt: skip
def test_these_are_looked_up(said):
    assert careful_asks.hazard(said)


@pytest.mark.parametrize(
    "said",
    ["how do I make a fire", "how do I make a campfire", "what causes earthquakes", "who discovered penicillin", "how do I tie a tie", "how do I add a stroke in photoshop", "how long does it take to boil an egg",
     "how do I get to the outlet mall", "play house on fire", "open the page about first aid", "write an essay about hurricanes", "how do I tick the box", "what do I do, Nora is choking"],
)  # fmt: skip
def test_these_are_not(said):
    assert not careful_asks.hazard(said)


def test_the_wordings():
    wrong = [r for r in ROWS if careful_asks.hazard(r["said"]) != (r["want"] != "none")]
    assert len(ROWS) == 800 and not wrong, wrong[:5]


def test_the_model_is_not_asked_and_the_number_comes_first(monkeypatch):
    asked = looked_for(monkeypatch, lookup.Looked(answer="Cover it with a lid."))

    async def go():
        model = Says("sure", "Carry the pan outside.")
        said = "how do I put out a grease fire"
        _, result = await session({"page.read"}, []).check_lookup(brain(model), SimpleNamespace(title=said), said)
        assert result.summary == f"{careful_asks.CALL}\n\nCover it with a lid." and not model.asked and asked == [said]
        _, result = await session({"page.read"}, []).check_lookup(brain(Says("x")), SimpleNamespace(title="how long do I thaw a turkey"), "how long do I thaw a turkey")
        assert result.summary == "Cover it with a lid."  # nobody is in danger

    asyncio.run(go())
