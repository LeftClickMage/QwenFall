"""The fixed cost of a step: no wait for a screen that cannot react, and no picture decoded twice."""

import asyncio
import time
from io import BytesIO

import pytest
from PIL import Image

from tantis.brain import effect
from tantis.brain.loop import QUIET_S, Brain, BrainConfig, shows_nothing
from tantis.capture.ring import FrameRing
from tantis.clock import SessionClock
from tantis.commands import parse_line
from tantis.types import Frame


@pytest.mark.parametrize("line", ["press cmd+c", "press ctrl+c", "hold shift", "hold cmd", "copy 10 10 40 40"])
def test_these_show_nothing(line):
    assert shows_nothing(parse_line(line, width=800, height=600))


@pytest.mark.parametrize("line", ["click 10 10", "press return", "press cmd+a", "press cmd+v", "press cmd+shift+c", "hold mouse", "type \"c\"", "scroll 10 10 0 300"])
def test_these_may_show_something(line):
    assert not shows_nothing(parse_line(line, width=800, height=600))


@pytest.mark.parametrize("pace", ["careful", "normal"])
@pytest.mark.parametrize("unseen", [True, False])
def test_the_wait_after_a_line(pace, unseen):
    async def go():
        brain = Brain.__new__(Brain)
        brain.cfg = BrainConfig(pace=pace, app_response_timeout_s=0.8)
        brain.ring, brain.clock = FrameRing(), SessionClock()
        brain._last_dispatch_t, brain._last_dispatch_client_t, brain._waited_for = 1.0, None, None
        brain._unseen = 1.0 if unseen else None
        start = time.monotonic()
        assert await brain._wait_reaction() is None
        return time.monotonic() - start

    took = asyncio.run(go())
    assert took < QUIET_S + 0.2 if unseen else took >= 0.75


def test_a_frame_is_decoded_once(monkeypatch):
    buf = BytesIO()
    Image.new("RGB", (320, 200), "white").save(buf, "JPEG")
    frame = Frame(buf.getvalue(), 320, 200, 0.0)
    effect._decoded.cache_clear()
    for _ in range(3):
        assert effect.changed([frame], [frame], 10, 10) is False
    assert effect._decoded.cache_info().misses == 1
