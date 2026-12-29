"""28 December: a check of statements against their sources thought past 700 tokens, was stopped, and was asked again from
the start: 100 s where 50 do. The checks alone then thought as far as they liked, which was half of the time of a report. Now it
answers from what it has thought when the limit comes (test_answers_from_its_thoughts_dec28.py), so the limit is low for all."""

import asyncio
from datetime import date

from tantis.brain import research_paper as rp


class Model:
    think_limit, reasoning_effort = 2500, "low"

    def __init__(self):
        self.limits = []

    async def stream(self, messages, *, images=(), tools=(), max_tokens=800):
        self.limits.append((messages[-1].content[:14], self.think_limit))
        yield "1. OK"


def writer(model):
    pages = rp._pages([("a.example", "Lamps", "https://a.example", None, ["The lamp was made in 1977 and it gives much light."])])
    return rp._Writer(model, "lamps", "", pages, date(2026, 12, 28), lambda: False, None)


def test_a_check_thinks_as_far_as_it_was_measured_to_need():
    model = Model()
    w = writer(model)
    asyncio.run(w.read_again({(0, 0): "The lamp was made in 1977 [1]."}))
    asyncio.run(w.ask("Say something."))
    assert model.limits == [("Each statement", rp.CHECK_THINK), ("Say something.", rp.THINK)]
    assert model.think_limit == 2500  # the writer's own copy is changed, never the model itself
