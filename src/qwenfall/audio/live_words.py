"""The words of a push to talk recording while the keys are still held.

The recording so far is transcribed again every fifth of a second while the
user speaks, and the text goes to the client to be shown. Nothing is planned
or run from it: the request is the full transcription after the release
(session.listen), which never uses this text.

Only with a speech model QwenFall runs itself. A cloud service would be sent,
and charge for, the same words many times over, and a Whisper server on this
computer may still be busy with them when the request arrives.

A pass covers at most MAX_PASS_S. Before a recording grows past that, its
first part is cut at a quiet moment, transcribed once more, and kept, so a
long recording costs no more per pass than a short one. Passes also take at
most half the time, and a speech model too slow for this is left alone,
so the transcription after the release does not have to wait for it. A model
that is still loading or was not used for a while is run once on silence as
soon as the keys are down, and the first pass never counts as slow.
"""

from __future__ import annotations

import asyncio
import sys
import time
from collections.abc import Awaitable, Callable

from .stt import STT
from .utterance import clean_transcript
from .vad import rms_dbfs

EVERY_S = 0.2
PACE = 2  # a pass takes at most 1/PACE of the time
MAX_PASS_S = 6.0  # Parakeet: about 120 ms a pass on an M4 Max
# A half-heard word can make the model guess a whole phrase: a pass adds this
# many words, and a few more for each second since the words last grew, so a
# fast talker is not left behind.
MAX_NEW_WORDS = 2
NEW_WORDS_A_SECOND = 3
SLOW_S = 0.6  # two passes in a row slower than this and the recording goes on without live words


class LiveWords:
    """feed(audio, voiced) after each chunk; stop() at the release."""

    def __init__(self, stt: STT, rate: int, show: Callable[[str], Awaitable[None]]):
        self.stt, self.rate, self.show = stt, rate, show
        self.over = False
        self.kept = ""  # the text of the parts already cut off
        self.start = 0  # bytes they cover
        self.covered = 0  # bytes of the recording the last pass saw
        self.next_t = 0.0
        self.slow = 0
        self.last = ""
        self.last_end = 0  # bytes of the recording the shown words came from
        self.task: asyncio.Task | None = None
        self.began = time.monotonic()
        self.passes: list[tuple[float, float, int]] = []  # start, seconds, words
        self.woke = 0.0
        self.first: float | None = None  # when the first words were shown

    def feed(self, audio: bytearray, voiced: int) -> None:
        """`voiced`: how many bytes of `audio` there are up to the last sound."""
        if self.task is None and not self.over and getattr(self.stt, "cold", False):
            self.task = asyncio.get_running_loop().create_task(self._wake())
            return
        if self.over or voiced <= self.covered or time.monotonic() < self.next_t:
            return
        if self.task is not None and not self.task.done():
            return
        self.covered = len(audio)
        cut = None
        if len(audio) - self.start > MAX_PASS_S * self.rate * 2:
            cut = self._quiet_moment(audio)
        self.task = asyncio.get_running_loop().create_task(self._pass(bytes(audio[self.start : cut]), cut, len(audio)))

    def stop(self) -> None:
        """No words after this, also not from a pass that is still running."""
        gave_up, self.over = self.over, True
        # For brain.log: times and counts, never a word of what was said.
        ran = ", ".join(f"{at:.1f}+{took:.2f} s ({n})" for at, took, n in self.passes[:6])
        print(
            f"live words: held {time.monotonic() - self.began:.1f} s, "
            + (f"first words after {self.first:.1f} s" if self.first is not None else "none shown")
            + (f", woken in {self.woke:.1f} s" if self.woke else "")
            + f", {len(self.passes)} passes (words): {ran or 'none'}"
            + (", gave up" if gave_up else ""),
            file=sys.stderr,
            flush=True,
        )

    def _quiet_moment(self, audio: bytearray) -> int:
        """Where to cut: the quietest 0.2 s in the last half of the part."""
        step = int(self.rate * 0.1) * 2
        first = self.start + (len(audio) - self.start) // 2 // step * step
        at = min(range(first, len(audio) - 2 * step, step), key=lambda i: rms_dbfs(bytes(audio[i : i + 2 * step])))
        return at + step

    async def _wake(self) -> None:
        try:
            await self.stt.warm()
        except Exception:
            self.over = True  # the transcription after the release reports it
        self.woke = time.monotonic() - self.began

    async def _pass(self, pcm: bytes, cut: int | None, end: int = 0) -> None:
        t0 = time.monotonic()
        try:
            text = clean_transcript(await self.stt.transcribe(pcm, self.rate))
        except Exception:
            self.over = True  # the transcription after the release reports it
            return
        took = time.monotonic() - t0
        self.passes.append((t0 - self.began, took, len(text.split())))
        self.next_t = t0 + max(EVERY_S, PACE * took)
        if len(self.passes) == 1 and took > SLOW_S:
            # 26 December, the app just opened: the first pass took 1 to 2 s, the next one waited as long again, and nothing
            # was shown before the keys were let go. The next one starts at once, on all that was said meanwhile.
            self.next_t = 0.0
        else:
            self.slow = self.slow + 1 if took > SLOW_S else 0
        if self.slow == 2:
            self.over = True
        if self.over:
            return
        if cut is not None:
            self.kept, self.start = f"{self.kept} {text}".strip(), cut
            self.covered = cut  # the rest comes with the next pass, in one piece
            self.next_t = 0.0
            return
        # The model ends every part with a full stop; mid-sentence it would flicker.
        words = f"{self.kept} {text.rstrip(' .,;:!?…。、，！？')}".split()
        grown = max(0, end - self.last_end) / (2 * self.rate)
        shown = len(self.last.split()) + MAX_NEW_WORDS + int(NEW_WORDS_A_SECOND * grown)
        if len(words) > shown:
            self.covered = self.start  # the others come with the next pass, also in a pause
        text = " ".join(words[:shown])
        if text and text != self.last:
            self.last, self.last_end = text, end
            if self.first is None:
                self.first = time.monotonic() - self.began
            await self.show(text)
