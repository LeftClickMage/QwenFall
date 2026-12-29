"""The waits of brain/steps.py, without the waiting: each sleep moves a clock that only that module reads, so it looks as
often and gives up at the same point as before (28 December: of 192 s of two test files, 188 s were such sleeps). Only for tests
whose pretend screen changes when a key or click is sent, not after some real time."""

import asyncio
import time

from tantis.brain import steps


class _Time:
    def __init__(self):
        self.skipped = 0.0

    def monotonic(self) -> float:
        return time.monotonic() + self.skipped

    def __getattr__(self, name):
        return getattr(time, name)


class _Asyncio:
    def __init__(self, clock: _Time):
        self.clock = clock

    async def sleep(self, seconds: float, result=None):
        self.clock.skipped += max(0.0, seconds)
        await asyncio.sleep(min(seconds, 0.001))  # the other tasks still get their turn
        return result

    def __getattr__(self, name):
        return getattr(asyncio, name)


def install(monkeypatch):
    clock = _Time()
    monkeypatch.setattr(steps, "time", clock)
    monkeypatch.setattr(steps, "asyncio", _Asyncio(clock))
    return clock
