"""Reads the screen while the user is still speaking.

Reading the instructions and one picture takes a small model on this Mac 1.5
to 3 s, writing the next line 0.3 s (19 December 2026, Qwen3.5 4B). Cloud
voice models feel instant because pictures go in while the user talks, so that
only the last words are left to read. Here the same: from the first sound, the
newest picture is read, again at most every READ_EVERY_S, and the task starts
from the picture that was read last. Nothing is planned or done before the
request is complete, and nothing leaves this Mac.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from io import BytesIO

from PIL import Image, ImageChops

from ..types import Frame

READ_EVERY_S = 2.0
LONGEST_S = 60.0  # a microphone left open does not keep the GPU busy
OLDEST_S = 5.0  # an older picture is not worth starting from
SAME_PAGE = 0.5  # at least this share of the screen stayed as it was


def same_page(a: Frame, b: Frame) -> bool:
    """The same page, though a video or a picture on it may have moved on."""
    if a is b or a.jpeg == b.jpeg:
        return True
    if (a.width, a.height, a.meta.get("display")) != (b.width, b.height, b.meta.get("display")):
        return False
    try:
        small = []
        for f in (a, b):
            with Image.open(BytesIO(f.jpeg)) as im:
                im.draft("L", (f.width // 4, f.height // 4))
                small.append(im.convert("L").resize((32, 20), Image.Resampling.BOX))
    except (OSError, ValueError):
        return False
    counts = ImageChops.difference(*small).histogram()
    return sum(counts[:6]) >= SAME_PAGE * sum(counts)


class ScreenAhead:
    """start() at the first sound, hear(words) while they come, take(task) when the request is known."""

    def __init__(self, provider, ring, prompt_for: Callable[[str], str | None], once: bool = False):
        """`once`: one picture only. Live hears all talk, most of it not for QwenFall."""
        self.provider, self.ring, self.prompt_for, self.once = provider, ring, prompt_for, once
        self.words = ""
        self.read: tuple[str, Frame] | None = None  # the last picture that was read, and after which instructions
        self.reading: tuple[str, Frame] | None = None
        self.over = False
        self.task: asyncio.Task | None = None

    def start(self) -> None:
        self.task = asyncio.get_running_loop().create_task(self._run())

    def hear(self, words: str) -> None:
        """What was said so far: some requests (videos, notes) have instructions of their own."""
        self.words = words

    def last_one(self, task: str) -> None:
        """The request is known, and the model is asked something short about it before it is planned: what is being read
        now is the last, when it fits `task`. Another one would only stand in the way of that question."""
        self.over = True
        if self.reading is not None and self.reading[0] != self.prompt_for(task):
            self.cancel()

    def cancel(self) -> None:
        self.over = True
        if self.task is not None:
            self.task.cancel()

    async def _run(self) -> None:
        began, last = time.monotonic(), float("-inf")
        while not self.over and time.monotonic() - began < LONGEST_S:
            frame, prompt = self.ring.newest(), self.prompt_for(self.words)
            if frame is not None and prompt:
                other = self.read is None or self.read[0] != prompt
                moved = self.read is None or self.read[1].jpeg != frame.jpeg
                if other or moved and time.monotonic() - last >= READ_EVERY_S:
                    last = time.monotonic()
                    self.reading = prompt, frame
                    if not await self.provider.read_ahead(prompt, frame):
                        return  # this server cannot: the task reads for itself, as before
                    self.read, self.reading = self.reading, None
                    if self.once:
                        return
                    continue
            await asyncio.sleep(0.1)

    async def rest(self, task: str, now: float) -> None:
        """No more reading. One that is under way and fits `task` is waited for:
        it is the same work. Any other makes room for the request."""
        self.over = True
        prompt = self.prompt_for(task)
        if self.reading is not None and self.reading[0] == prompt and self._fits(self.reading[1], now):
            await asyncio.gather(self.task, return_exceptions=True)
        else:
            self.cancel()

    async def take_any(self, now: float) -> tuple[str, Frame] | None:
        """What was read last, and after which instructions: for a question
        that can be asked after any of them."""
        self.over = True
        if self.reading is not None and self._fits(self.reading[1], now):
            await asyncio.gather(self.task, return_exceptions=True)
        else:
            self.cancel()
        return self.read if self.read is not None and self._fits(self.read[1], now) else None

    async def take(self, task: str, now: float) -> Frame | None:
        """The picture to start `task` from, or None for the newest one."""
        await self.rest(task, now)
        prompt = self.prompt_for(task)
        if self.read is None or self.read[0] != prompt or not self._fits(self.read[1], now):
            return None
        return self.read[1]

    def _fits(self, frame: Frame, now: float) -> bool:
        newest = self.ring.newest()
        return newest is not None and (
            newest.jpeg == frame.jpeg or now - frame.t <= OLDEST_S and same_page(frame, newest)
        )
