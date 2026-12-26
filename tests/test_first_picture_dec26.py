"""A task waits for the first picture until the app has started its capture again (26 December): macOS had restarted
its capture service, and the capture made ready before that started without an error and showed nothing."""

import asyncio
import re
from pathlib import Path

from qwenfall.capture.ring import FIRST_PICTURE_S, FrameRing
from qwenfall.types import Frame

SIGHT = Path(__file__).parents[1] / "app/Sources/QwenFallCore/ScreenSight.swift"


def test_the_brain_waits_longer_than_three_new_tries_of_the_app():
    text = SIGHT.read_text()
    first = float(re.search(r"static let first = ([\d.]+)", text)[1])
    tries = int(re.search(r"failures < (\d+)", text)[1])
    assert FIRST_PICTURE_S > first * (2**tries - 1) + 2


def test_a_picture_that_comes_late_is_enough():
    async def run():
        ring = FrameRing()
        reader = asyncio.create_task(ring.wait_first())
        await asyncio.sleep(0.05)
        assert not reader.done()
        frame = Frame(b"", 1, 1, 1)
        ring.push(frame)
        assert await reader is frame

    asyncio.run(run())
