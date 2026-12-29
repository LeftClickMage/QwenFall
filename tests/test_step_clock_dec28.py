"""The time of a step that the brain wrote itself does not count from the model's last reply.

History showed up to 288 s of "think" for the steps of a form: each was measured from a model call minutes before it."""

import asyncio
import time

from test_brain import make


def _clocks(written: bool):
    brain, provider, _, _ = make('click 10 10\ndone "ok"\n', verify_done=False)
    old = provider.stream

    async def stream(*a, **k):
        async for text in old(*a, **k):
            yield text

    provider.stream = stream
    if written:
        async def own_line():
            provider.timing.headers_at = time.monotonic() - 200.0  # what a call long ago left behind
            return 'done "ok"'

        brain._write_text = own_line
    return asyncio.run(brain.run("check the page")).timings[0].clocks()


def test_a_written_line_is_timed_from_this_turn():
    c = _clocks(written=True)
    assert c["transport"] is None  # nothing was sent to a model
    assert 0 <= c["inference"] < 5000


def test_a_line_of_the_model_is_timed_as_before():
    c = _clocks(written=False)
    assert c["transport"] is not None and c["inference"] is not None and c["inference"] >= 0
