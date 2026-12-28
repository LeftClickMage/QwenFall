"""Live on this computer (live/local.py): only while it is on, and only for words meant for Tantis."""

import asyncio
import time
from types import SimpleNamespace

import pytest

from tantis import leading
from tantis.live import local
from tantis.live.local import LocalLive


class Session:
    platform = "macos"

    def __init__(self):
        self.cfg = SimpleNamespace(stt="parakeet:v3", provider="fake", live_hears="meant")
        self.started, self.events, self.stops = [], [], 0
        self.current, self.busy, self.last_error, self.request_pointer = None, False, None, None

    async def emit(self, kind, **data):
        self.events.append((kind, data))

    async def label(self, _text): ...

    async def start(self, text, user=False):
        self.started.append((text, user))
        self.current = len(self.started)
        return {"task_id": self.current}

    async def stop(self):
        self.stops += 1
        self.current, self.busy = None, False

    def turn_busy(self):
        return self.busy

    def guard_tripped(self):
        return False

    ahead = led = asking = None
    steps = ()
    began = ""  # the first step that runs while the words are still coming

    async def step_ahead(self, text):
        if self.led or not self.began or not text.lower().startswith(self.began):
            return False
        self.led = self.began, "https://www.google.com"
        self.current = 50
        return True

    async def after_step(self, text):
        led, self.led = self.led, None
        return text if led is None else leading.without_step(text, led[0]) or ""

    def look_ahead(self, once=False): ...

    def forget_ahead(self): ...

    def file_steps(self, text): ...

    def skips_again(self, _text):
        return None


class STT:
    def __init__(self, *texts):
        self.texts = list(texts)

    async def transcribe(self, _pcm, _rate):
        return self.texts.pop(0)


@pytest.fixture
def model(monkeypatch):
    asked = []

    async def for_tantis(_provider, text):
        asked.append(text)
        return text.startswith("please")

    monkeypatch.setattr(local, "for_tantis", for_tantis)
    monkeypatch.setattr(local, "heard_speech", lambda _pcm, _rate: True)
    monkeypatch.setattr("tantis.providers.get_provider", lambda *_: None)
    return asked


def hear(*texts, before=None, then=None):
    async def go():
        s = Session()
        live = LocalLive(s, stt=STT(*texts))
        if before:
            before(s)
        await live.start()
        for _ in texts:
            live.heard.put_nowait(b"pcm")
            await asyncio.sleep(0.02)
        if then:
            await then(s, live)
        await live.close()
        return s

    return asyncio.run(go())


def test_a_request_runs_and_talk_does_not(model):
    s = hear("please find the cheapest flight", "she said it was fine")
    assert s.started == [("please find the cheapest flight", True)]
    assert len(model) == 2


@pytest.mark.parametrize(
    "heard",
    ["Hey Tantis, find my notes", "Tantis find my notes", "Tentis, find my notes", "Tantus. Find my notes"]
    + ["Tempest, find my notes", "Hey Tauntis, find my notes", "Hey Tontis, find my notes", "Tent is, find my notes"],
)
def test_its_name_needs_no_check_however_it_was_heard(heard, model):
    assert hear(heard).started == [("Find my notes", True)] and model == []


@pytest.mark.parametrize("talk", ["What are the chances of that?", "The tent is wet", "Titus, find my notes", "Dentists, find some"])
def test_words_like_its_name_are_checked(talk, model):
    assert hear(talk).started == [] and model == [talk]


def test_its_name_alone_starts_nothing_and_with_stop_stops(model):
    assert hear("Tantis.").started == []
    assert hear("Tentis, stop").stops >= 1


def test_stop_stops(model):
    s = hear("stop")
    assert s.stops >= 1 and s.started == []


def test_switching_off_stops_its_task_and_hears_nothing_more(model):
    async def off(s, live):
        assert s.current == 1
        await live.close()
        assert s.stops == 1 and all(t.done() for t in live.loops)
        live.heard.put_nowait(b"pcm")
        await asyncio.sleep(0.05)

    assert len(hear("please open it", then=off).started) == 1


def test_a_task_live_did_not_start_goes_on(model):
    def typed(s):
        s.current, s.busy = 99, True

    s = hear("please open it", before=typed)
    assert s.started == [] and s.stops == 0 and s.current == 99


def test_a_request_said_while_busy_waits_for_its_turn(model):
    async def free(s, _live):
        assert s.started == []
        s.busy = False
        end = time.monotonic() + 2
        while not s.started and time.monotonic() < end:
            await asyncio.sleep(0.02)

    assert len(hear("please open it", before=lambda s: setattr(s, "busy", True), then=free).started) == 1


def set_to(choice):
    return lambda s: setattr(s.cfg, "live_hears", choice)


def test_only_its_name_counts_when_set_so(model):
    s = hear(
        "please find my notes",
        "scroll down",
        "Hey Tantis, open Safari",
        "Hey Tantis, quit Mail",
        "Tantis what time is it",
        "Tentis, scroll down",
        "Hey Tan, open Notes",  # only the full name counts
        before=set_to("name"),
    )
    assert [t for t, _ in s.started] == ["Open Safari", "Quit Mail", "What time is it", "Scroll down"] and model == []
    assert hear("stop", before=set_to("name")).stops >= 1


@pytest.mark.parametrize("choice", ["name", "meant"])
def test_a_pause_after_its_name_is_fine_once(choice, model):
    s = hear("Hey Tantis.", "find my notes", "she said it was fine", before=set_to(choice))
    assert [t for t, _ in s.started] == ["find my notes"]


def test_everything_counts_when_set_so(model):
    assert hear("she said it was fine", before=set_to("all")).started == [("she said it was fine", True)]
    assert model == []


# 17 December: with a shorter name, sounds and half sentences
# started tasks ("Uh uh", "And", "Make me an uh", "Cold down.").
@pytest.mark.parametrize("bit", ["Uh uh", "Yeah.", "And", "Make me an uh", "Tantis, um.", "Tantis and"])
def test_filler_and_half_sentences_start_nothing(bit, model):
    assert hear(bit).started == [] and model == []


@pytest.mark.parametrize("text", ["open Safari", "Find my notes.", "stop", "What time is it?", "Make a new note"])
def test_short_requests_are_worth_hearing(text):
    assert local.worth_hearing(text)


def test_talk_before_a_request_is_left_out():
    # "It's talking to itself. Okay." went into a note as its text.
    assert local.the_request("It's talking to itself. Okay. Make a new note.") == "Make a new note."
    assert local.the_request("I should be able to do Okay. Make a new note.") == "Make a new note."
    assert local.the_request("Find the cheapest flight to Boston.") == "Find the cheapest flight to Boston."


def test_its_name_then_talk_then_a_request_runs_only_the_request(model):
    assert hear("Tantis, that was fast. Open Safari.").started == [("Open Safari.", True)]
