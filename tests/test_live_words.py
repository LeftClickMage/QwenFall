"""Live words (audio/live_words.py): what the user says is shown while the talk
keys are held, and never becomes the request."""

import asyncio
import time

import pytest

from qwenfall.audio import local_speech
from qwenfall.audio.live_words import MAX_NEW_WORDS, MAX_PASS_S, LiveWords
from qwenfall.server import session as session_module
from test_early_stt import RATE, quiet, voiced
from test_server import HEADER, client, send, until


class GrowingSTT:
    """One word for each half second, like a recognizer hearing more and more."""

    def __init__(self, took=0.0, words=None):
        self.took, self.words, self.sizes = took, words, []

    async def transcribe(self, pcm, rate):
        self.sizes.append(len(pcm))
        await asyncio.sleep(self.took)
        n = len(pcm) // rate  # two bytes a sample
        return self.words or " ".join(f"w{i}" for i in range(n)) + "."


def run(stt, chunks, stop_after=None):
    async def go():
        shown = []

        async def show(text):
            shown.append(text)

        live, audio = LiveWords(stt, RATE, show), bytearray()
        for i, (chunk, spoken) in enumerate(chunks):
            if i == stop_after:
                live.stop()
            audio.extend(chunk)
            live.next_t = 0.0  # no real waiting between passes
            live.feed(audio, len(audio) if spoken else live.covered)
            await asyncio.sleep(0)
            if stop_after is None and live.task:
                await live.task
        if live.task:
            await live.task
        return shown, live

    return asyncio.run(go())


def test_words_grow_without_the_full_stop_and_only_when_they_change():
    shown, _ = run(GrowingSTT(), [(voiced(500), True), (voiced(100), True), (voiced(400), True)])
    assert shown == ["w0", "w0 w1"]


def test_quiet_audio_is_not_transcribed_again():
    stt = GrowingSTT()
    run(stt, [(voiced(500), True), (quiet(500), False), (quiet(500), False)])
    assert len(stt.sizes) == 1


def test_a_wild_guess_adds_only_a_couple_of_words():
    shown, _ = run(GrowingSTT(words="is not going to be able to"), [(voiced(300), True)])
    assert shown == ["is not"] and MAX_NEW_WORDS == 2


def test_after_a_while_without_new_words_more_come_at_once():
    stt = GrowingSTT(words="is")
    shown, live = run(stt, [(voiced(300), True)])
    assert shown == ["is"]
    stt.words = "is not going to be able to"

    async def go():
        out = []

        async def show(text):
            out.append(text)

        live.show, live.over = show, False
        await live._pass(voiced(300), None, live.last_end + 2 * RATE * 2)  # 2 s later
        return out

    assert asyncio.run(go()) == ["is not going to be able to"]


def test_nothing_is_shown_after_the_release():
    shown, _ = run(GrowingSTT(took=0.01), [(voiced(500), True), (voiced(500), True)], stop_after=1)
    assert shown == []


def test_a_long_recording_keeps_its_start_and_short_passes():
    stt = GrowingSTT()
    shown, live = run(stt, [(voiced(500), True)] * 60)  # 30 s
    assert max(stt.sizes) <= (MAX_PASS_S + 0.5) * RATE * 2
    assert live.start > 0 and shown[-1].startswith("w0 w1 w2 ") and len(shown[-1].split()) >= 55


def test_a_slow_speech_model_is_left_alone(monkeypatch):
    monkeypatch.setattr("qwenfall.audio.live_words.SLOW_S", 0.001)
    stt = GrowingSTT(took=0.01)
    _, live = run(stt, [(voiced(500), True)] * 6)
    assert live.over and len(stt.sizes) == 3  # the first one may be slow: the model was not in memory


async def _talk(monkeypatch, local):
    monkeypatch.setattr(session_module, "is_local", lambda spec: local)
    out = []
    async with client() as (ws, s):
        s.cfg.stt_early, s.cfg.stt = "on", "fake:search for jev"
        for i in range(20):
            await ws.send(HEADER.pack(2, i / 10, 18 + i) + voiced(100))
            await asyncio.sleep(0.03)
        await send(ws, "input.audio.end")
        while not (out and out[-1]["final"]):
            out.append(await until(ws, "live.transcript"))
    return out


def test_session_sends_words_while_held_then_the_final_text(monkeypatch):
    out = asyncio.run(_talk(monkeypatch, local=True))
    assert out[-1] == {"role": "user", "text": "search for jev", "final": True}
    assert len(out) > 1 and all(not t["final"] and "search for jev".startswith(t["text"]) for t in out[:-1])


def test_any_other_speech_service_gets_the_recording_once(monkeypatch):
    out = asyncio.run(_talk(monkeypatch, local=False))
    assert [t["final"] for t in out] == [True]


def test_esc_twice_while_the_speech_is_transcribed_starts_no_task(monkeypatch):
    stt = GrowingSTT(took=0.4, words="write an essay")
    monkeypatch.setattr(session_module, "make_stt", lambda *a, **kw: stt)

    async def go():
        async with client() as (ws, s):
            await ws.send(HEADER.pack(2, 0, 18) + voiced(600))
            await send(ws, "input.audio.end")
            await asyncio.sleep(0.1)
            await send(ws, "computer.input.nack", scope="escape", cmd_ids=[], released=[])
            await until(ws, "computer.label.updated", label="Paused")
            await asyncio.sleep(0.6)  # past the end of that transcription
            return s.job, s.tasks.list()

    assert asyncio.run(go()) == (None, [])


class RealTimeSTT(GrowingSTT):
    """Its first run is slow, as the model is not in memory. Hears nothing in less than half a second."""

    def __init__(self, first, later=0.03, cold=False):
        super().__init__(later)
        self.first, self.cold, self.woken = first, cold, 0

    async def warm(self):
        self.woken += 1
        await asyncio.sleep(self.first)
        self.first, self.cold = 0.0, False

    async def transcribe(self, pcm, rate):
        wait, self.first = self.first, 0.0
        await asyncio.sleep(wait)
        return await super().transcribe(pcm, rate)


def talk(stt, seconds, until=None):
    """A recording in real time: what was shown, and when. `until`: silence after that."""

    async def go():
        shown, t0 = [], time.monotonic()

        async def show(text):
            shown.append((time.monotonic() - t0, text))

        live, audio = LiveWords(stt, RATE, show), bytearray()
        said = 0
        for i in range(int(seconds * 10)):
            loud = until is None or i < until * 10
            audio.extend(voiced(100) if loud else quiet(100))
            said = len(audio) if loud else said
            live.feed(audio, said)
            await asyncio.sleep(max(0, t0 + (i + 1) / 10 - time.monotonic()))
        live.stop()
        return shown, live

    return asyncio.run(go())


@pytest.mark.parametrize("first", [1.0, 1.5])
@pytest.mark.parametrize("cold", [False, True])
def test_a_slow_first_run_does_not_keep_the_words_until_the_release(first, cold):
    """26 December: right after the start nothing showed before the keys were let go."""
    shown, live = talk(RealTimeSTT(first, cold=cold), 2.2)
    assert shown and shown[0][0] < first + 0.45 and live.slow == 0


def test_words_said_while_the_model_wakes_show_in_the_pause_after_them():
    shown, _ = talk(RealTimeSTT(1.0, cold=True), 1.8, until=0.8)
    assert shown and shown[0][0] < 1.4


def test_a_model_that_is_awake_is_not_woken():
    stt = RealTimeSTT(0.0)
    shown, _ = talk(stt, 0.9)
    assert stt.woken == 0 and shown and shown[0][0] < 0.9


def test_a_model_that_does_not_load_is_left_alone():
    class Broken(RealTimeSTT):
        async def warm(self):
            raise RuntimeError("no model")

    shown, live = talk(Broken(0.0, cold=True), 0.5)
    assert shown == [] and live.over and not live.passes


def test_the_log_has_times_and_no_words(capfd):
    talk(GrowingSTT(words="open my secret diary"), 0.5)
    line = capfd.readouterr().err
    assert "live words: held 0." in line and "first words after" in line
    assert not any(word in line for word in ("secret", "diary", "open"))


def test_only_two_slow_passes_in_a_row_end_the_words(monkeypatch):
    monkeypatch.setattr("qwenfall.audio.live_words.SLOW_S", 0.02)

    async def show(_text):
        pass

    async def go():
        stt = GrowingSTT()
        live = LiveWords(stt, RATE, show)
        for took in (0.0, 0.04, 0.0, 0.04, 0.0):
            stt.took = took
            await live._pass(voiced(500), None, 1)
        return live.over

    assert asyncio.run(go()) is False


def test_the_model_on_this_mac_knows_when_it_is_cold(monkeypatch):
    ran = []

    class Loaded:
        spec = "parakeet:v3"

        def transcribe(self, pcm, rate, hint=""):
            ran.append(pcm)
            return ""

    stt = local_speech.LocalTranscription("parakeet:v3")
    monkeypatch.setattr(local_speech, "_model", None)
    monkeypatch.setattr(local_speech, "_used", 0.0)
    assert stt.cold
    monkeypatch.setattr(local_speech, "_model", Loaded())
    asyncio.run(stt.warm())
    assert not stt.cold and ran and not any(ran[0])  # it ran, on silence
    assert local_speech.LocalTranscription("whisper:small").cold
    monkeypatch.setattr(local_speech, "_used", time.monotonic() - local_speech.REST_S - 1)
    assert stt.cold
