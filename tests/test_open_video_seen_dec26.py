"""26 December: "Open the ... video on my screen" took 35 s, and the video had been playing for 16 of them. The request before
it had been spoken over while it was still being understood, and what read the screen ahead for it went on for a minute: each
question to the model waited behind it. And the model was asked twice more after the click, although the address said that the
video was open. Made-up videos."""

import asyncio
from types import SimpleNamespace

import pytest
from test_background_recovery import ack, client, frame, send, until
from test_skips_and_ahead import Reader, as_brain_host, picture, planner, prompt_for, reads

from qwenfall.brain import ahead as ahead_mod
from qwenfall.brain import loop
from qwenfall.brain.ahead import ScreenAhead
from qwenfall.brain.videos import opens_one_video
from qwenfall.capture.ring import FrameRing
from qwenfall.commands import parse_line
from qwenfall.server import session as session_mod

SAID = "Open the Nora Films video on my screen."
RESULTS, VIDEO, OTHER = (f"https://www.youtube.com/{x}" for x in ("results?search_query=nora", "watch?v=abc", "watch?v=xyz"))


@pytest.mark.parametrize("ends", ["spoken over", "crashed"])
def test_the_reading_ends_with_its_request(monkeypatch, ends):
    monkeypatch.setattr(ahead_mod, "READ_EVERY_S", 0.0)
    as_brain_host(monkeypatch, "macos")
    planner(monkeypatch, [['done "x"']], [])
    asked = asyncio.Event()

    async def reword(*_a):
        asked.set()
        if ends == "crashed":
            raise RuntimeError("the model is gone")
        await asyncio.Event().wait()

    monkeypatch.setattr(session_mod, "reword", reword)

    async def run():
        async with client("drive", platform="macos", drive_consent=True) as (_ws, s):
            s.cfg.provider = "openrouter:test/planner"
            s.may_reword = lambda *_a: True
            ring, reader = FrameRing(), Reader()
            ring.push(picture(0, t=1.0))
            ahead = s.ahead = ScreenAhead(reader, ring, prompt_for)
            ahead.last_one = lambda _task: None  # whatever is under way
            ahead.start()
            await reads(reader, 1)
            await s.start(SAID, user=True)
            job = s.job
            await asyncio.wait_for(asked.wait(), 3)
            if ends == "spoken over":
                await s.stop()
            await asyncio.wait_for(asyncio.gather(job, return_exceptions=True), 3)
            await asyncio.sleep(0.05)
            before = len(reader.reads)
            for i in range(4):  # the video plays on
                ring.push(picture(20 * i + 20, t=2.0 + i))
                await asyncio.sleep(0.12)
            assert ahead.task.done() and len(reader.reads) == before

    asyncio.run(run())


def test_no_new_reading_once_the_request_is_known(monkeypatch):
    """What is being read is of use to the planner; one more would only keep the short question waiting."""
    monkeypatch.setattr(ahead_mod, "READ_EVERY_S", 0.0)

    async def run():
        for task, kept in (("hello", True), ("play the video", False)):
            ring, reader = FrameRing(), Reader()
            first = ring.push(picture(0, t=1.0))
            reader.gate = asyncio.Event()
            a = ScreenAhead(reader, ring, prompt_for)
            a.start()
            await reads(reader, 1)
            a.last_one(task)
            reader.gate.set()
            ring.push(picture(90, t=1.5))
            await asyncio.sleep(0.25)
            assert len(reader.reads) == 1 and a.task.done()
            assert await a.take(task, 2.0) is (first if kept else None)

    asyncio.run(run())


def after_click(monkeypatch, addresses, titles, task=SAID, before=RESULTS, ran="click 600 350 left"):
    real = asyncio.sleep
    monkeypatch.setattr(loop.asyncio, "sleep", lambda _s: real(0))
    left, names = list(addresses), list(titles)
    now = SimpleNamespace(title=names[0])

    async def read():
        return left.pop(0) if len(left) > 1 else left[0]

    async def controls(_f):
        now.title = names.pop(0) if len(names) > 1 else names[0]

    b = SimpleNamespace(
        _ran=[parse_line(ran)], page_address=object(), _leads=lambda: True, task=task, _page_before=before, _title_before=titles[0], app_title=lambda: now.title,
        _read_page=read, _stopping=lambda: False, _controls_now=controls, ring=SimpleNamespace(newest=lambda: None), _log=lambda *a, **k: None, _reading=None,
    )  # fmt: skip
    return asyncio.run(loop.Brain._opened_video(b))


@pytest.mark.parametrize("browser", ["", " — Zen Browser"])  # Safari has the bare title
def test_the_address_says_that_the_video_is_open(monkeypatch, browser):
    old, new = f"nora - YouTube{browser}", f"(3) A Night In A Tower - YouTube{browser}"
    done = 'done "Playing: A Night In A Tower"'
    assert after_click(monkeypatch, [VIDEO], [old, new]) == done
    assert after_click(monkeypatch, [RESULTS, RESULTS, VIDEO], [old, old, new]) == done  # it takes a moment
    assert after_click(monkeypatch, [OTHER], [old, new], before=VIDEO) == done  # one beside the open video
    assert after_click(monkeypatch, [VIDEO], [old]) == 'done "The video is open"'  # a title that comes late


@pytest.mark.parametrize("app", ["Safari", "Zen"])
def test_the_model_is_not_asked_again(monkeypatch, app):
    as_brain_host(monkeypatch, "macos")
    planner(monkeypatch, [["click 600 350"], ['done "the model answered"']], asked := [])
    where, sent = SimpleNamespace(url=RESULTS, title="nora - YouTube", read="nora - YouTube"), []  # `read`: with the controls

    async def settled(_b):
        return False

    async def run():
        async with client("drive", platform="macos", drive_consent=True) as (ws, s):
            s.cfg.provider = "openrouter:test/planner"
            s.confirmations, real = False, s.brain

            def brain(*a, **kw):
                b = real(*a, **kw)
                b.provider.brief, b.space, b.eyes = True, "norm1000", object()

                async def address():
                    return where.url

                async def controls(_frame):
                    where.read = where.title
                    return []

                async def same(cmd, frame, *_a):
                    return cmd, frame

                b.page_address, b.controls, b.app_title, b._come_to_rest = address, controls, lambda: where.read, same
                return b

            s.brain, s.may_reword = brain, lambda *_a: False
            await send(ws, "client.state", frontmost_app=app)
            await send(ws, "input.text.append", text=SAID)
            seq = 18
            monkeypatch.setattr(loop.Brain, "_settle", settled)
            while not sent or not sent[-1].startswith("done"):
                c = (await until(ws, "computer.commands"))["cmds"][0]
                sent.append(c["line"])
                if c["line"].startswith("click"):
                    where.url, where.title = VIDEO, "A Night In A Tower - YouTube"
                await ack(ws, c)
                await ws.send(frame(seq, ("gray", "white", "navy")[seq % 3]))
                await send(ws, "media.frame.meta", seq=seq, display=7, changed_rect=[0, 0, 90, 40])
                seq += 1
            await asyncio.wait_for(asyncio.shield(s.job), 5)

    asyncio.run(run())
    assert sent[-1] == 'done "Playing: A Night In A Tower"' and len(asked) == 1, sent


def test_else_the_model_goes_on(monkeypatch):
    for kw in (
        dict(addresses=[RESULTS]),  # the click did nothing
        dict(addresses=[VIDEO], before=VIDEO),  # that video was open before
        dict(addresses=["https://www.youtube.com/@NoraFilms"]),
        dict(addresses=["https://shop.example.com/"]),  # an ad
        dict(addresses=[""]),
        dict(addresses=[VIDEO], before=""),  # not known where it was
        dict(addresses=[VIDEO], ran="scroll 500 500 0 300"),
        dict(addresses=[VIDEO], task="Open the Nora Films video and like it"),
    ):
        assert after_click(monkeypatch, titles=["A - YouTube"], **kw) == "", kw


@pytest.mark.parametrize(
    "said",
    [SAID, "open the nora films video", "can you open up that video about towers", "click on the video with the red car", "play the Nora Films video on this page", "please pull up the video at the bottom", "watch that tower video for me"],
)  # fmt: skip
def test_only_a_video_is_asked_for(said):
    assert opens_one_video(said)


@pytest.mark.parametrize(
    "said",
    [
        "open the Nora Films video and turn on captions", "open the Nora Films video, then skip to 4:05", "open the Nora Films video and tell me how long it is",
        "open the Nora Films video in full screen", "open the Nora Films video at 1.5x speed", "don't open the Nora Films video", "open the video from my desktop folder",
        "what is the Nora Films video about", "open the comments of the video and write hello", "open the Nora Films channel", "pause the video", "play the video", "summarize the video on my screen",
        "open the description of the video", "open the comments on this video", "get the link of the video", "open the transcript of the video", "press the button below the video", "show the most replayed part of the video",
    ],
)  # fmt: skip
def test_more_or_something_else_is_asked_for(said):
    assert not opens_one_video(said)
