"""Live on this computer: no company hears the microphone.

    mic PCM -> voice detection -> speech-to-text on this Mac -> is it for QwenFall?
            -> Session.start: instant commands, else the planner, which sees the screen

It exists only between `live.start` and `live.stop` (the Live switch in the
app). Turning Live off throws away what was heard and not yet acted on, and
stops a task that Live started.

The microphone is always open here, so not everything it hears is a request.
Words that say QwenFall's name or are an instant command count. For the rest the
planner's model is asked, with the words alone; without a clear yes, nothing runs.
`live_hears` changes that: only after its name, or everything.

People stop to think in the middle of a sentence. Words that need more after
them ("Can you open") wait for the rest, and what is added to a request that
has not done anything yet joins it. A new request ends the task Live started
before; "and then ..." waits for it.
"""

from __future__ import annotations

import asyncio
import re
import time
from contextlib import suppress
from typing import Any

from .. import instant
from ..audio.live_words import LiveWords
from ..audio.local_speech import is_local
from ..audio.stt import make_stt
from ..audio.utterance import clean_transcript, heard_speech, is_stop
from ..audio.vad import EnergyVAD
from ..own_name import OWN_NAME
from ..providers.base import Message

RATE = 24_000
WAIT_S = 60.0  # a request said while a task runs waits this long for its turn
CHECK_TIMEOUT_S = 6.0
PAUSE_MS = 700  # silence that ends an utterance: half a second cut sentences in two (19 December)
JOIN_S = 2.5  # half a sentence waits this long for the rest
MORE_S = 4.0  # "... on YouTube", said this soon after a request, belongs to it
TALKING_S = 45.0  # after a task, the next words are likely about it
CALLED_S = 8.0  # "Hey QwenFall" and a pause: what comes this soon after is for it
# clean_transcript has already put the name right where it was misheard.
_NAMED = re.compile(rf"^(?:(?:ok|okay|so|um|uh|hey|hi)[\s,]+)*{OWN_NAME}\b[\s,.:!?-]*", re.I)

# Said around the room, heard by an open microphone: on 17 December "Yeah.",
# "Uh uh", "And" and "Make me an uh" each started a task. A request has at
# least two real words, or is one of these; and it does not stop on a word
# that needs another after it.
_FILLER = set(
    "uh um uhm er ah oh hmm mm mhm huh yeah yes yep yup no nope ok okay so and but or like well right "
    "see hey hi wow cool nice alright".split()
)
_ONE_WORD = set("again undo back next continue pause play resume scroll refresh reload save copy paste stop".split())
_UNFINISHED = set(
    "a an the and or but to of for with my your his their our in on at from uh um like into about if because then so".split()
)
# Nothing can be done with these until more is said: "Can you open", "Find out what Jordan's".
_CUT_OFF = re.compile(
    r"(?:(?:can|could|would|will) you|i (?:want|need) (?:you )?to|please|(?:open|find|look up|search for|show|tell|give|make|create|write|play|put"
    r"|click|press|go|pull up|send|add|what|who|where|how|which|when)(?: (?:me|out|up))?|\w+(?<!it)(?<!that)(?<!what)(?<!there)(?<!here)(?<!let)['’]s)$",
    re.I,
)
# Goes on from what was just said, instead of asking for something new.
_ADDS = re.compile(r"^(?:(?:uh|um|oh)[\s,]+)*(?:and|then|after that|also|plus|but)\b", re.I)
_REST_OF_IT = re.compile(r"^(?:on|in|at|from|with|by|for|to|of|about|into|that|which|who|where|because|or)\b", re.I)
# Imperatives that begin a request after some chatter ("I should be able to do
# okay. Make a new note."): the request starts at the last one.
_ASKS = re.compile(
    r"^(?:(?:please|now|then|ok(?:ay)?|so|and|hey)[\s,]+)*(?:can you|could you|would you|will you|please|open|close|quit|make|create|add|"
    r"put|write|type|find|search|look|show|tell|play|pause|scroll|click|press|go|send|turn|set|start|pull|give|"
    r"take|move|delete|copy|paste|read|summari[sz]e|translate|what|how|why|who|when|where)\b",
    re.I,
)


# Words that mean something only after a request: an order about what is there now.
_GOES_ON = re.compile(
    r"(?:(?:and|then|also|now|no|uh|um|ok|okay)[\s,]+)*(?:(?:open|click|press|play|close|delete|select|choose|pick|read|solve|show|send|do|try)\b.*"
    r"|(?:the )?(?:first|second|third|fourth|last|next|other|left|right|top|bottom) (?:one|video|result|link|button|problem|question|option|page)\W*)$",
    re.I,
)


def worth_hearing(text: str) -> bool:
    """A request, not filler or half a sentence (`_FILLER`)."""
    words = re.findall(r"[a-z0-9']+", text.lower())
    if not words or words[-1] in _UNFINISHED:
        return False
    real = [w for w in words if w not in _FILLER]
    return len(real) >= 2 or (len(real) == 1 and real[0] in _ONE_WORD)


def unfinished(text: str) -> bool:
    """Half a sentence: the speaker only stopped to think."""
    words = re.sub(r"[\s.,!?…]+$", "", text.strip())
    last = re.findall(r"[a-z0-9']+", words.lower())[-1:]
    if not last or text.rstrip().endswith("?") and len(words.split()) > 3:
        return False
    return (
        last[0] in _UNFINISHED
        or bool(_CUT_OFF.search(words))
        and len(words.split()) <= (6 if "'" not in words[-3:] else 40)
    )


def the_request(text: str) -> str:
    """From the last sentence that asks for something on, when talk came
    before it; else all of it."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text.strip()) if p.strip()]
    for i in range(len(parts)):
        if instant.types_this(" ".join(parts[i:])):
            return " ".join(parts[i:])  # all that follows is to be typed, requests in it too
    for i in range(len(parts) - 1, 0, -1):
        if _ASKS.match(parts[i]) and worth_hearing(parts[i]):
            return " ".join(parts[i:])
    return text


# Small models need the two sides spelled out. Asked only "a request for a
# computer assistant, or talk?", a 4B took 28 of 32 bits of talk for requests.
FOR_QWENFALL = """A computer's microphone is always on. You get the words it just heard. Decide who they are for.
computer: asks for something that can be done or answered on a computer: apps, files, web pages, search, mail, calendar, reminders, notes, settings, music, online shopping, or a question about facts or the screen.
people: said to another person, a remark about what is going on ("it's talking to itself", "see the little bit", "that was fast"), a story, an opinion, a feeling, a video or the news, half a sentence, words that make no sense, or something only a person in the room can do.
Reply with one word: computer or people.

Words: "{text}\""""


async def for_qwenfall(provider, text: str) -> bool | None:
    """Whether these words are meant for QwenFall. False when the model does
    not clearly say so, None when it did not answer (busy with a task)."""
    said = ""
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_S):
            prompt = FOR_QWENFALL.format(text=text.replace('"', "'")[:600])
            async for chunk in provider.stream([Message("user", prompt)], max_tokens=8):
                said += chunk
    except TimeoutError:
        return None
    except Exception:
        return False
    return re.sub(r"[^a-z]", "", said.lower()).startswith("computer")


class LocalLive:
    """What Session keeps in `live`: the same calls as LiveAgent."""

    name = "local"
    max_fps = 0.0  # it sends no video anywhere: the planner reads the newest frame

    def __init__(self, session, stt=None):
        self.s = session
        self.backend = self  # Session reads the provider's name there
        self.stt = stt or make_stt(session.cfg.stt, session.cfg)
        self.audio: asyncio.Queue[bytes] = asyncio.Queue(maxsize=500)
        self.heard: asyncio.Queue[bytes] = asyncio.Queue(maxsize=3)
        self.waiting: tuple[str, float] | None = None  # the newest request said while a task ran
        self.part = ("", 0.0)  # half a sentence, and when it ended
        self.asked = ("", float("-inf"))  # the last request that ran, and when it was heard
        self.refused = ""  # the waiting words that were looked at while a task ran
        self.speaking = False
        self.words: LiveWords | None = None
        self.shown = False  # words that are not final are on the screen
        self.called = float("-inf")  # when only its name was said
        self.task_id: int | None = None  # the task Live started last
        self.loops: list[asyncio.Task] = []
        self.handling: asyncio.Task | None = None

    async def start(self) -> None:
        if warm := getattr(self.stt, "warm", None):
            await warm()  # a missing speech model is said now, not at the first word
        self.loops = [asyncio.create_task(self._listen()), asyncio.create_task(self._requests())]

    def feed_audio(self, pcm: bytes) -> None:
        """Client mic PCM16 24 kHz. Never blocks the receive loop."""
        if not self.audio.full():
            self.audio.put_nowait(pcm)

    def cancel_tools(self) -> list[asyncio.Task]:
        """Stop: forget the request being looked at and the one waiting."""
        self.waiting, self.part, self.asked = None, ("", 0.0), ("", float("-inf"))
        t = self.handling
        if t is None or t.done() or t is asyncio.current_task():
            return []
        t.cancel()
        return [t]

    async def close(self) -> None:
        ending = [*self.cancel_tools(), *(t for t in self.loops if t is not asyncio.current_task())]
        for t in ending:
            t.cancel()
        await asyncio.gather(*ending, return_exceptions=True)
        if self.task_id is not None and self.s.current == self.task_id:
            with suppress(Exception):  # the client may be gone already
                await self.s.stop()  # Live is off: what it started ends too

    # ------------------------------------------------------------------ hearing
    async def _listen(self) -> None:
        vad = EnergyVAD(rate=RATE, hangover_ms=PAUSE_MS, max_utterance_s=45.0)
        while True:
            pcm = await self.audio.get()
            for ev in vad.feed(pcm, emit_speech=False):
                if ev.kind == "start":
                    self.speaking = True
                    self._hear_along()
                    await self.s.emit("live.activity", who="user", active=True)
                    if self.waiting is None and (self.handling is None or self.handling.done()):
                        self.s.look_ahead(once=True)  # for the request that this may be
                elif ev.kind == "end":
                    self.speaking = False
                    if self.words is not None:
                        self.words.stop()
                        self.words = None
                    if not self.heard.full():
                        self.heard.put_nowait(ev.pcm)
                    await self.s.emit("live.activity", who="user", active=False)
            if self.words is not None and (so_far := vad.utterance()):
                self.words.feed(bytearray(so_far), len(so_far))

    def _hear_along(self) -> None:
        """The words while they are said, as in push to talk; only with a
        speech model on this Mac."""
        self.shown = False
        if is_local(self.s.cfg.stt):
            self.words = LiveWords(self.stt, RATE, self._so_far)

    async def _so_far(self, text: str) -> None:
        """Talk around the room is not shown: only words that begin like a
        request, or say its name. "Open Google, then ..." opens Google now."""
        said = self._without_name(text)
        if not (
            _NAMED.match(text)
            or self.part[0]
            or self.s.cfg.live_hears != "name"
            and (_ASKS.match(said) or self._just_talked())
        ):
            return
        if self.part[0]:
            text = f"{self.part[0].rstrip(' .,!?…')} {text}"
        busy = self.s.turn_busy()
        if len(text.split()) >= 2 and not busy:
            self.shown = True
            if self.s.ahead is not None:
                self.s.ahead.hear(text)
            await self.s.emit("live.transcript", role="user", text=instant.with_colon(text), final=False)
        if not busy and self.waiting is None and await self.s.step_ahead(self._without_name(text)):
            self.task_id = self.s.current

    def _just_talked(self) -> bool:
        return time.monotonic() - self.asked[1] <= TALKING_S

    async def _requests(self) -> None:
        while True:
            try:
                async with asyncio.timeout(0.25 if self.waiting or self.part[0] else None):
                    pcm = await self.heard.get()
            except TimeoutError:
                pcm = None
            if pcm is None and self.part[0]:
                if self.speaking or time.monotonic() - self.part[1] < JOIN_S:
                    continue
                # Nothing more came: these words are all there is.
                text, self.part = self.part[0], ("", 0.0)
                self.waiting, self.refused = (text, time.monotonic()), ""
            self.handling = asyncio.create_task(self._words(pcm) if pcm is not None else self._next())
            await asyncio.gather(self.handling, return_exceptions=True)
            self.s.forget_ahead()  # a task that started has taken it

    async def _words(self, pcm: bytes) -> None:
        if not heard_speech(pcm, RATE):
            return
        now = time.monotonic()
        try:
            text = clean_transcript(await self.stt.transcribe(pcm, RATE))
        except Exception as exc:
            self.s.last_error = f"{type(exc).__name__}: {exc}"[:300]
            await self.s.emit("error", code="audio", message="Live could not turn that into text")
            return
        if not text:
            return
        (before, _), self.part = self.part, ("", 0.0)
        if is_stop(text) or is_stop(self._without_name(text)):
            await self.s.stop()
            await self.s.emit("live.transcript", role="user", text=text, final=True)
            await self.s.label("Listening")
            return
        if before:
            text = f"{before.rstrip(' .,!?…')} {text[:1].lower() + text[1:] if _REST_OF_IT.match(text) else text}"
        if unfinished(text):
            self.part = text, now
            return
        if self.s.led is not None:
            # Its first step ran while it was said: the rest is meant as well.
            rest = await self.s.after_step(self._without_name(text))
            await self.s.emit("live.transcript", role="user", text=text, final=True)
            if rest and not self.s.turn_busy():
                await self._run(rest, show=False)
            return
        if joined := await self._belongs_to_last(text, now):
            text = joined
        elif self.waiting is not None and _ADDS.match(text):
            text = f"{self.waiting[0]} {text}"  # both still wait
        self.waiting, self.refused = (text, now), ""
        await self._next()

    async def _belongs_to_last(self, text: str, now: float) -> str:
        """The request of a moment ago with these words added, when it has not
        done anything yet: it starts again with all of them."""
        last, at = self.asked
        if not last or now - at > MORE_S or not (_REST_OF_IT.match(text) or _ADDS.match(text)):
            return ""
        s = self.s
        if not s.turn_busy() or s.current != self.task_id or s.steps or s.asking:
            return ""
        self.handling, mine = None, self.handling  # stop() must not end this
        await s.stop()
        self.handling = mine
        return f"{last.rstrip(' .!?')} {text[:1].lower() + text[1:]}"

    @staticmethod
    def _without_name(text: str) -> str:
        rest = _NAMED.sub("", text, count=1)
        return text if rest == text else rest[:1].upper() + rest[1:]

    async def _next(self) -> None:
        """Run the waiting request once nothing else does."""
        if self.waiting is None:
            return
        text, at = self.waiting
        if time.monotonic() - at > WAIT_S:
            self.waiting = None
        if self.waiting is None:
            return
        s = self.s
        if s.turn_busy():
            # Something new instead of the task: the user would hold the talk
            # keys for it, which ends the old one. Here the words do.
            if s.current is None or s.current != self.task_id or s.asking or self.refused == text or _ADDS.match(text):
                return
            self.refused = text
            meant = await self._meant(text)
            if meant is None:
                return  # the model is busy with the task: looked at once that is over
            if not meant:
                self.waiting = None
                return
            if s.turn_busy():
                self.handling, mine = None, self.handling  # stop() must not end this
                await s.stop()
                self.handling = mine
                await s.label("Listening")
            self.waiting = None
            if not s.guard_tripped():
                await self._run(text)
            return
        self.waiting = None
        if await self._meant(text) and not s.turn_busy() and not s.guard_tripped():
            await self._run(text)
        elif self.shown:
            self.shown = False
            await s.emit("live.transcript", role="user", text="", final=True)  # it was not for QwenFall

    async def _meant(self, text: str) -> bool | None:
        called, self.called = time.monotonic() - self.called <= CALLED_S, float("-inf")
        instantly = instant.match(self._without_name(text), platform=self.s.platform) is not None
        instantly = instantly or self.s.skips_again(self._without_name(text)) is not None and worth_hearing(text)
        instantly = instantly or self.s.file_steps(self._without_name(text)) is not None
        if _NAMED.match(text):
            # Its name alone waits for the request; after it, a request.
            rest = self._without_name(text)
            return not rest or instantly or worth_hearing(rest)
        if not instantly and self._just_talked() and (not worth_hearing(text) or _ADDS.match(text)):
            # "The second one." or "And open it.", right after a request.
            instantly = bool(_GOES_ON.match(text.strip()))
        if not (instantly or worth_hearing(text)):
            return False  # "Yeah.", "Make me an uh": also not after its name
        if called or self.s.cfg.live_hears == "all":
            return True
        if self.s.cfg.live_hears == "name":
            return False
        if instantly:
            return True
        from ..providers import get_provider

        if self.s.ahead is not None:  # one question at a time: behind a reading, this one would time out
            await self.s.ahead.rest(the_request(self._without_name(text)), self.s.clock.now())
        return await for_qwenfall(get_provider(self.s.cfg.provider, self.s.cfg), text)

    async def _run(self, text: str, show: bool = True) -> None:
        from ..server.dispatch import MissingKey

        s = self.s
        self.shown = False
        if show:
            await s.emit("live.transcript", role="user", text=instant.with_colon(text), final=True)
        text = the_request(self._without_name(text))
        if not text:
            self.called = time.monotonic()  # only its name: the request comes next
            return
        s.request_pointer = None
        self.asked = text, time.monotonic()
        try:
            self.task_id = (await s.start(text, user=True))["task_id"]  # spoken by the user
        except Exception as exc:
            code = "missing_key" if isinstance(exc, MissingKey) else "live"
            s.last_error = f"{type(exc).__name__}: {exc}"[:300]
            await s.emit("error", code=code, message=str(exc)[:300] or "That request did not start")

    def summary(self) -> dict[str, Any]:
        return {"provider": self.name, "cost_usd": 0.0}
