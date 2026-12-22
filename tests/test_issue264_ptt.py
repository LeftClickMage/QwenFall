"""Issue #264: push to talk must never answer with the generic bad_event."""

import asyncio

from qwenfall.providers.fake import FakeProvider

from test_server import HEADER, client, frame, send, until

# Not silence: the brain never transcribes a silent recording.


def voiced(n):
    return b"\x00\x10\x00\xf0" * (n // 4)


def test_quick_tap_without_audio_is_not_a_bad_event():
    async def run():
        async with client() as (ws, s):
            await send(ws, "input.audio.end", pointer=dict(x=1, y=2))
            err = await until(ws, "error")
            assert err["code"] == "audio_empty", err
            # The session still works afterwards.
            await ws.send(HEADER.pack(2, 0, 1) + voiced(160))
            await send(ws, "input.audio.end")
            await until(ws, "task.updated", title="search")

    asyncio.run(run())


def test_talking_again_while_transcribing_replaces_the_first_words(monkeypatch):
    gate = asyncio.Event()
    calls = []

    class SlowSTT:
        name = "fake:slow"

        async def transcribe(self, pcm, rate):
            calls.append(len(pcm))
            if len(calls) == 1:
                await gate.wait()
                return "open the wrong thing"
            return "search"

    monkeypatch.setattr("qwenfall.server.session.make_stt", lambda *a, **kw: SlowSTT())

    async def run():
        async with client() as (ws, s):
            await ws.send(HEADER.pack(2, 0, 1) + voiced(160))
            await send(ws, "input.audio.end")
            await asyncio.sleep(0.05)
            await ws.send(HEADER.pack(2, 0, 2) + voiced(320))
            await send(ws, "input.audio.end")
            heard = await until(ws, "live.transcript", final=True)
            assert heard["text"] == "search", heard
            gate.set()
            await until(ws, "task.updated", title="search")
            assert [t.title for t in s.tasks.list()] == ["search"]

    asyncio.run(run())
    assert calls == [160, 320]  # each with its own audio only


def test_every_stop_is_answered_with_paused():
    """The app waits for it before it shows anything again (talkStarted)."""

    async def run():
        async with client() as (ws, s):
            for _ in range(2):  # the second time the label is "Paused" already
                await send(ws, "computer.input.nack", scope="user-input", cmd_ids=[], released=[])
                await asyncio.wait_for(until(ws, "computer.label.updated", label="Paused"), 2)

    asyncio.run(run())


def test_talking_again_stops_the_task_and_starts_the_new_one(monkeypatch):
    words = iter(["search for a long time", "find the calendar"])

    class STT:
        name = "fake:two"

        async def transcribe(self, pcm, rate):
            return next(words)

    class Planner(FakeProvider):
        async def stream(self, *args, **kwargs):
            await asyncio.Future()
            yield ""

    monkeypatch.setattr("qwenfall.server.session.make_stt", lambda *a, **kw: STT())
    monkeypatch.setattr("qwenfall.server.session.get_provider", lambda *a: Planner())

    async def run():
        async with client() as (ws, s):
            await ws.send(frame())
            await ws.send(HEADER.pack(2, 0, 1) + voiced(160))
            await send(ws, "input.audio.end")
            await until(ws, "computer.label.updated", label="Thinking")
            await send(ws, "computer.input.nack", scope="user-input", cmd_ids=[], released=[])
            await ws.send(HEADER.pack(2, 0, 2) + voiced(160))
            await send(ws, "input.audio.end")
            await until(ws, "task.updated", title="find the calendar", state="active")
            assert s.describe(s.tasks.list()[0])["state"] == "stopped"

    asyncio.run(asyncio.wait_for(run(), 10))
