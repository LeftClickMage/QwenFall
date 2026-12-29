"""What a long job is at, in a few words, for the bubble at the top right.

The owner, 26 December: the three dots of Autopilot say what it works on. Single commands name themselves (activity.py); a job
of many turns says here which part of it this is. Never private words: no answers of the user's, nothing that is typed.
"""

from __future__ import annotations

import asyncio
import math
import time
from collections.abc import Awaitable, Callable

from ..activity import short
from ..instant import is_browser


async def say_stage(brain, words: str) -> None:
    """For code that is handed a brain; a stand-in may not have this."""
    if (does := getattr(brain, "_does", None)) is not None:
        await does(words)


def which_question(e, number: int | None = None) -> str:
    """ "question 3 of 10", "question 7" as the page numbers it, "the question"; "" when all of them are done. `e`: exam.Exam."""
    at = len(e.done) + 1
    if at > e.count:
        return ""
    if e.count not in (1, math.inf) and number in (None, 0, at):
        return f"question {at} of {int(e.count)}"
    return f"question {number}" if number else "the question"


class Stages:
    doing: Callable[[str], Awaitable] | None = None  # the session's
    hands_free: Callable[[], Awaitable] | None = None  # the session's: the mouse is the user's again
    stage_doing: str = ""  # said in this turn: it wins over the words of a single command

    async def _browser_came(self, seconds: float = 8.0) -> bool:
        """The browser is in front, or comes there soon: another app was, when the page was opened (29 December: a report asked for with
        TextEdit in front was given up 10 ms after its search was opened)."""
        until = time.monotonic() + seconds
        while not is_browser(self.frontmost_app()):
            if time.monotonic() > until or self._stopping():
                return False
            await asyncio.sleep(0.1)
        return True

    async def _hands_off(self) -> None:
        """Only words are still to come, so the user can have the mouse back. For places where nothing is pressed after them."""
        if self.hands_free is not None and not getattr(getattr(self, "cfg", None), "guide", False):
            try:
                await self.hands_free()
            except Exception:  # noqa: BLE001, S110 (only the colour of a bubble)
                pass

    async def _does(self, words: str) -> None:
        """Tells the app what is being worked on. No job fails for it."""
        words = short(words)
        if not words or words == self.stage_doing or getattr(getattr(self, "cfg", None), "guide", False):
            return
        self.stage_doing = words
        if self.doing is not None:
            try:
                await self.doing(words)
            except Exception:  # noqa: BLE001, S110 (only words in a bubble)
                pass
