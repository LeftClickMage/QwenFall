"""Skipping in a video, and the screen read while the user speaks (19 December 2026)."""

import asyncio
from io import BytesIO
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from qwenfall.brain import ahead as ahead_mod
from qwenfall.brain.ahead import ScreenAhead, same_page
from qwenfall.brain.prompt import brief_prompt
from qwenfall.brain.steps import Steps
from qwenfall.brain.videos import best_title, hunt_for, only_plays, pick_for, wants_some_video, words_to_search
from qwenfall.capture.ring import FrameRing
from qwenfall.commands import Command, LineParser, Rejected, parse_line
from qwenfall.providers import openai_compatible as oc
from qwenfall.providers.base import Message, ProviderError
from qwenfall.server.dispatch import moving
from qwenfall.server.session import _NO_REQUEST
from qwenfall.skips import Skip, first_keys, key_speed, keys_left, pressed, seconds, skip_again, skip_at_the_end, skip_request, skips_somewhere
from qwenfall.types import Frame
from brain_host import as_brain_host
from test_background_recovery import ack, client, frame, planner, send, until
from test_failed_runs_dec19 import hunt, rows


@pytest.mark.parametrize(
    "text, want",
    [
        ("Skip to five minutes in the video.", 300),
        ("Skip to twenty five skip to twenty-two minutes.", 1320),
        ("Skip to twenty-five.", 1500),
        ("Can you skip to 22:10 please?", 1330),
        ("Jump to 1:02:03", 3723),
        ("Go to the 10 minute mark", 600),
        ("go to minute five", 300),
        ("Skip five minutes into the video", 300),
        ("Skip the first two minutes", 120),
        ("skip to an hour and five minutes", 3900),
        ("skip to two and a half minutes", 150),
        ("skip to 2 minutes and a half", 150),
        ("skip to five minutes thirty", 330),
        ("skip to 5 minutes and 30 seconds in this video", 330),
        ("go back to the beginning of the video", 0),
        ("skip to half an hour", 1800),
    ],
)
def test_a_time_to_skip_to(text, want):
    assert skip_request(text) == Skip(want)


@pytest.mark.parametrize(
    "text, want",
    [
        ("Skip ahead 30 seconds", 30),
        ("skip 30 seconds", 30),
        ("Go back two minutes", -120),
        ("rewind 10 seconds", -10),
        ("fast forward a minute", 60),
        ("skip another 5 minutes", 300),
        ("jump forward by 90 seconds in the video", 90),
        ("go 15 seconds back", -15),
    ],
)
def test_a_time_to_skip_by(text, want):
    assert skip_request(text) == Skip(want, by=True)


@pytest.mark.parametrize(
    "text",
    [
        "Skip the ad",
        "Set a timer for five minutes",
        "Go to YouTube",
        "go five minutes",
        "Skip to the next video",
        "Move the meeting to 5 pm",
        "Go to the second tab",
        "Skip",
        "go back",
        "Go back to the first page",
        "open the video and skip to five minutes",
        "Remind me in 5 minutes",
        "go to 5 guys menu",
    ],
)
def test_no_skip(text):
    assert skip_request(text) is None


def test_the_keys_for_a_time():
    assert Skip(1320).lines() == ["press 0", "press l x132"]
    assert Skip(1335).lines() == ["press 0", "press l x133", "press right"]
    assert Skip(0).lines() == ["press 0"]
    assert Skip(-30, by=True).lines() == ["press j x3"]
    assert Skip(5, by=True).lines() == ["press right"]
    assert Skip(0, middle=True).lines() == ["press 5"]
    assert Skip(36000).lines() == []
    assert Skip(3723).words() == "Skipped to 1:02:03"
    assert seconds("soon") is None


def test_a_model_can_skip():
    def lines(text):
        return [p.raw for p in LineParser(width=100, height=100).feed(text + "\n")]

    assert lines("skip 5:00") == ["press 0", "press l x30"]
    assert lines("skip +30") == ["press l x3"]
    assert lines("skip -5") == ["press left"]
    assert lines("skip to 2 minutes") == ["press 0", "press l x12"]
    assert skips_somewhere("open his latest video and skip to five minutes")
    assert "skip 5:00" in brief_prompt("open MrBeast's latest video and skip to 5 minutes")
    assert "skip 5:00" not in brief_prompt("play a MrBeast video")


def test_only_keys_that_move_are_repeated():
    cmd = parse_line("press l x132")
    assert isinstance(cmd, Command) and cmd.args["keys"] == ["l"] * 132
    for line in ("press return x3", "press delete x9", "press l x0", "press l x1000", "press cmd+l x2"):
        assert isinstance(parse_line(line), Rejected), line


@pytest.mark.parametrize(
    "task, name, plays",
    [
        ("Find the most recent Mr. Beast video.", "Mr. Beast", False),
        ("play the latest video from Ryan Trahan", "Ryan Trahan", True),
        ("Watch MrBeast's newest video", "MrBeast", True),
    ],
)
def test_the_newest_video_of_someone(task, name, plays):
    hunt = hunt_for(task)
    assert (hunt.name, hunt.age.how, hunt.plays) == (name, "new", plays) and hunt.age.fits("3 days ago")


def picture(video=0, page="white", t=0.0, seq=1):
    im = Image.new("RGB", (640, 400), page)
    ImageDraw.Draw(im).rectangle((20, 60, 300, 250), fill=(video, 255 - video, 90))
    b = BytesIO()
    im.save(b, "JPEG")
    return Frame(jpeg=b.getvalue(), width=640, height=400, t=t, seq=seq)


def test_a_click_on_a_video_that_plays_is_no_miss():
    frames = [picture(v, seq=i) for i, v in enumerate((0, 60, 120, 180), 1)]
    on_video, beside = parse_line("click 100 100"), parse_line("click 500 300")
    assert moving(on_video, frames[2], frames, frames[3])
    assert not moving(beside, frames[2], frames, frames[3])
    still = [picture(0, seq=1), picture(0, seq=2), picture(0, seq=3)]
    assert not moving(on_video, still[2], still, picture(200, seq=4))  # it only moved now: look again
    assert not moving(on_video, frames[2], frames, picture(180, "black", seq=4))  # another page


def test_same_page():
    assert same_page(picture(0), picture(200)) and not same_page(picture(0), picture(0, "black"))


class Reader:
    def __init__(self, ok=True):
        self.ok, self.reads, self.gate = ok, [], None

    async def read_ahead(self, system, frame):
        self.reads.append((system, frame))
        if self.gate:
            await self.gate.wait()
        return self.ok


def prompt_for(words):
    return "video" if "video" in words else "plain"


async def reads(reader, n):
    async with asyncio.timeout(3):
        while len(reader.reads) < n:
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.02)


def test_the_task_starts_from_the_picture_that_was_read(monkeypatch):
    async def run():
        ring, reader = FrameRing(), Reader()
        first = ring.push(picture(0, t=1.0))
        a = ScreenAhead(reader, ring, prompt_for)
        a.start()
        await reads(reader, 1)
        ring.push(picture(90, t=1.5))  # the video goes on: not read again at once
        await asyncio.sleep(0.25)
        assert len(reader.reads) == 1
        assert await a.take("scroll down a bit", 2.0) is first

        # Words about a video have instructions of their own: read with them.
        a = ScreenAhead(reader, ring, prompt_for)
        a.start()
        await reads(reader, 2)
        a.hear("play the video")
        await reads(reader, 3)
        assert [s for s, _ in reader.reads] == ["plain", "plain", "video"]
        assert await a.take("play the video", 2.0) is ring.newest()

        # Another page by now, too old, or other instructions: the newest picture.
        for now, task, page in ((2.0, "x", "black"), (60.0, "x", "white"), (2.0, "video", "white")):
            ring.push(picture(0, t=1.0))
            a = ScreenAhead(reader, ring, prompt_for)
            a.start()
            await reads(reader, len(reader.reads) + 1)
            ring.push(picture(50, page, t=1.5))
            assert await a.take(task, now) is None

    asyncio.run(run())


def test_a_reading_under_way_is_waited_for_only_when_it_fits():
    async def run():
        ring, reader = FrameRing(), Reader()
        ring.push(picture(0, t=1.0))
        reader.gate = asyncio.Event()
        a = ScreenAhead(reader, ring, prompt_for)
        a.start()
        await reads(reader, 1)
        asyncio.get_running_loop().call_later(0.05, reader.gate.set)
        assert await a.take("hello", 1.5) is ring.newest()

        reader.gate = asyncio.Event()  # never set
        a = ScreenAhead(reader, ring, prompt_for)
        a.start()
        await reads(reader, 2)
        async with asyncio.timeout(1):
            assert await a.take("play the video", 1.5) is None

    asyncio.run(run())


def test_live_reads_one_picture_and_a_server_that_cannot_is_left_alone(monkeypatch):
    monkeypatch.setattr(ahead_mod, "READ_EVERY_S", 0.0)

    async def run():
        for reader, once in ((Reader(), True), (Reader(ok=False), False)):
            ring = FrameRing()
            ring.push(picture(0, t=1.0))
            a = ScreenAhead(reader, ring, prompt_for, once)
            a.start()
            await reads(reader, 1)
            ring.push(picture(90, t=1.2))
            await asyncio.sleep(0.25)
            assert len(reader.reads) == 1 and a.task.done()

    asyncio.run(run())


def provider(monkeypatch, fails=None):
    posts, asked = [], []

    async def post_json(url, *, payload, **_):
        posts.append((url, payload))
        if fails:
            raise fails
        return {}

    async def sse_json(url, *, payload, **_):
        asked.append(payload)
        yield {"choices": [{"delta": {"content": 'done "ok"'}}]}

    monkeypatch.setattr(oc, "post_json", post_json)
    monkeypatch.setattr(oc, "sse_json", sse_json)
    monkeypatch.setattr(oc, "_read", {})
    p = oc.OpenAICompatibleProvider(
        "qwen3.5:4b", None, "http://localhost:11434/v1", vendor="ollama", think_off=True, small_pictures=True
    )
    return p, posts, asked


async def ask(p, frame, system="Rules.\n"):
    return "".join([c async for c in p.stream([Message("system", system), Message("user", "Task: x")], images=[frame])])


def test_the_beginning_of_a_request_is_read_once(monkeypatch):
    p, posts, asked = provider(monkeypatch)

    async def run():
        a, b = picture(0), picture(200)
        assert await p.read_ahead("Rules.\n", a)
        assert await ask(p, a) and len(posts) == 1 and len(asked) == 1
        url, body = posts[0]
        assert url == "http://localhost:11434/api/generate" and body["raw"] and len(body["images"]) == 1
        assert body["prompt"] == (
            "<|im_start|>system\nRules.<|im_end|>\n<|im_start|>user\n[img-0]<|im_end|>\n<|im_start|>user\n"
        )
        await ask(p, b)
        assert len(posts) == 2  # another picture
        async for _ in p.stream([Message("user", "yes or no?")], images=[b]):
            pass
        assert len(posts) == 2  # a small question has no instructions to keep

    asyncio.run(run())


def test_a_server_that_cannot_read_ahead_is_asked_once(monkeypatch):
    p, posts, _ = provider(monkeypatch, ProviderError("HTTP 404"))

    async def run():
        assert not await p.read_ahead("Rules.", picture(0)) and not p.reads_ahead
        assert await ask(p, picture(0)) and len(posts) == 1

    asyncio.run(run())


def test_other_models_do_not_read_ahead():
    for model, small in (("qwen3-vl:8b", True), ("qwen3.5:4b", False), ("gemma3:4b", True)):
        assert not oc.OpenAICompatibleProvider(
            model, None, "http://localhost:11434/v1", small_pictures=small
        ).reads_ahead


def test_a_skip_at_the_end_of_a_longer_request():
    assert skip_at_the_end("Play the most recent Mr. Beast video and skip to 5 minutes") == Skip(300)
    assert skip_at_the_end("Open his video, and then skip ahead 30 seconds, please.") == Skip(30, by=True)
    for text in ("skip to 5 minutes and pause it", "play a video and go to sleep", "open the video"):
        assert skip_at_the_end(text) is None


WATCH = "Skip to twenty five skip to twenty-two minutes."


def skips(monkeypatch, task, shows, app="Orion", field=False, video=None):
    """What is sent for `task`, with the model's word for each look at the page. `video`: where the video is,
    how long it is and its speed, for a client that lists YouTube's bar."""
    looks, asked = list(shows), []

    async def youtube_video(_provider, _frame, _system):
        return looks.pop(0)

    monkeypatch.setattr("qwenfall.brain.loop.youtube_video", youtube_video)
    monkeypatch.setattr("qwenfall.brain.loop.AD_WAIT_S", 0.5)
    real_sleep = asyncio.sleep
    monkeypatch.setattr("qwenfall.brain.loop.asyncio.sleep", lambda s: real_sleep(min(s, 0.05)))
    as_brain_host(monkeypatch, "macos")
    planner(monkeypatch, [['done "the model answered"']], asked)
    sent = []

    async def run():
        async with client("drive", platform="macos", drive_consent=True) as (ws, s):
            s.cfg.provider = "openrouter:test/planner"
            s.confirmations = False
            real = s.brain

            def brain(*a, **kw):
                b = real(*a, **kw)
                b.provider.brief, b.space = True, "norm1000"
                monkeypatch.setattr(b, "_in_text_field", lambda: field)
                if video:

                    async def controls(_frame):
                        box = dict(x=1, y=1, w=9, h=9)
                        return [dict(box, role="AXSlider", title="Seek slider", value=f"{video[0]} of {video[1]}")]

                    b.controls = controls
                return b

            s.brain = brain
            await send(ws, "client.state", frontmost_app=app)
            seq = 18
            for one in [task] if isinstance(task, str) else task:
                await send(ws, "input.text.append", text=one)
                before = len(sent)
                while len(sent) == before or not sent[-1].startswith(("done", "say")):
                    c = (await until(ws, "computer.commands"))["cmds"][0]
                    sent.append(c["line"])
                    if video:
                        by = pressed([c["line"]]) * video[2]
                        video[0] = 0 if c["line"] == "press 0" else int(min(max(video[0] + by, 0), video[1]))
                    await ack(ws, c)
                    await ws.send(frame(seq, ("gray", "white", "navy")[seq % 3]))
                    await send(ws, "media.frame.meta", seq=seq, display=7, changed_rect=[0, 0, 90, 40])
                    seq += 1
                await asyncio.wait_for(asyncio.shield(s.job), 5)
            return list(s.history)

    asyncio.run(run())
    return sent


def test_it_skips_in_the_video_that_is_open(monkeypatch):
    assert skips(monkeypatch, WATCH, ["yes"]) == ["press 0", "press l x132", 'done "Skipped to 22:00"']


@pytest.mark.parametrize(
    "task, video, keys, at",
    [
        ("skip to 4:05", [60, 843, 1], ["press 0", "press l x24", "press right"], 245),
        ("skip to 4:05", [60, 843, 2], ["press 0", "press l x24", "press right", "press j x12"], 250),
        ("skip to 4:05", [60, 843, 1.5], ["press 0", "press l x24", "press right", "press j x8"], 247),
        ("skip to 4:05", [60, 843, 0.5], ["press 0", "press l x24", "press right", "press l x24", "press right"], 244),
        ("skip ahead 30 seconds", [60, 843, 1], ["press l x3"], 90),
        ("skip ahead 30 seconds", [60, 843, 2], ["press l x3", "press j", "press left"], 90),
        ("go back 10 seconds", [60, 843, 2], ["press j", "press right"], 50),
        # Twice as far would be past the end, where the next video opens: a part of the way first.
        ("skip to 10 minutes", [60, 634, 2], ["press 0", "press l x31", "press j"], 600),
        ("skip to 10 minutes", [60, 634, 1], ["press 0", "press l x31", "press l x29"], 600),
    ],
)
def test_a_skip_lands_where_it_should_at_any_speed(monkeypatch, task, video, keys, at):
    """23 December: YouTube multiplies its keys by the speed of the video."""
    sent = skips(monkeypatch, task, ["yes"], video=video)
    moves = [line for line in sent if line.startswith(("move", "wait"))]
    assert len(moves) == (0 if " to " in task else 4)  # from here: the bar may stand still until the pointer wakes it
    assert [line for line in sent[:-1] if line not in moves] == keys
    assert sent[-1].startswith('done "') and video[0] == at


def test_a_skip_past_the_end_is_told(monkeypatch):
    assert skips(monkeypatch, "skip to 20 minutes", ["yes"], video=[60, 634, 1]) == ['say "This video ends at 10:34."']


def test_the_keys_of_a_skip():
    assert key_speed(60, 30) == 2 and key_speed(31.2, 30) == 1 and key_speed(0, 30) is None and key_speed(5, 0) is None
    assert keys_left(4, 2) == [] and keys_left(-75, 1) == ["press j x7", "press left"] and keys_left(90000, 1) == []
    assert first_keys(["press 0", "press l x3", "press right"], 0, 843) == ["press 0", "press l x3", "press right"]
    assert first_keys(["press l x3"], 830, 843) == ["press l"]


class Player(Steps):
    """A video whose bar is an ad's for the first looks, or from the `after`th on."""

    def __init__(self, at, length, speed=1, ads=(), forever=False):
        self.at, self.length, self.speed, self.ads, self.looks, self.forever = at, length, speed, set(ads), 0, forever
        self.ring = SimpleNamespace(newest=lambda: None)
        self.sent = []

    async def _controls_now(self, _frame):
        self.looks += 1
        ad = self.forever or self.looks in self.ads
        el = lambda role, name, **k: dict(role=role, title=name, x=30, y=700, w=900, h=8, **k)  # noqa: E731
        out = [el("AXSlider", "Seek slider", value="2 of 6" if ad else f"{int(self.at)} of {self.length}")]
        out += [el("AXButton", "Pause (k)"), el("AXButton", "Full screen (f)")]
        return out + ([el("AXStaticText", "Sponsored")] if ad else [])

    def _log(self, *_a, **_k):
        pass

    def _stopping(self):
        return False

    async def skip(self, skip):
        written = await self._skip_keys(skip, None)
        while True:
            for line in written.split("\n"):
                if line.startswith(("done", "say")):
                    return line
                self.sent.append(line)
                self.at = 0 if line == "press 0" else self.at + pressed([line]) * self.speed
            written = await self._skip_checked(None)


@pytest.mark.parametrize("ads", [(), (1, 2, 3), (2,), (2, 3, 4), (3,)])
@pytest.mark.parametrize("speed", [1, 2])
def test_an_ad_is_waited_for(monkeypatch, ads, speed):
    """23 December: "This video ends at 0:05", and keys pressed into an ad."""
    real = asyncio.sleep
    monkeypatch.setattr("qwenfall.brain.steps.asyncio.sleep", lambda s: real(0))
    page = Player(60, 843, speed, ads)
    assert asyncio.run(page.skip(Skip(245))) == 'done "Skipped to 4:05"' and abs(page.at - 245) <= 5, page.sent


def test_an_ad_that_goes_on_is_told(monkeypatch):
    real = asyncio.sleep
    monkeypatch.setattr("qwenfall.brain.steps.asyncio.sleep", lambda s: real(0))
    monkeypatch.setattr("qwenfall.brain.steps.AD_S", 0.05)
    page = Player(60, 843, forever=True)
    assert asyncio.run(page.skip(Skip(245))) == 'say "An ad is playing. Ask me again when the video starts."'
    assert not page.sent


def test_it_leaves_the_search_box_first(monkeypatch):
    assert skips(monkeypatch, "go back 30 seconds", ["yes"], field=True)[:2] == ["press tab", "press j x3"]


def test_it_waits_for_an_ad(monkeypatch):
    assert skips(monkeypatch, WATCH, ["ad", "ad", "yes"])[-1] == 'done "Skipped to 22:00"'


def test_it_says_that_no_video_is_open(monkeypatch):
    assert skips(monkeypatch, WATCH, ["no"]) == ['say "I see no open YouTube video to skip in."']


def test_no_keys_outside_a_browser(monkeypatch):
    assert skips(monkeypatch, WATCH, [], app="Notes") == ['done "the model answered"']


BOSS = "Can you find Mr Who's the Boss's most recent video and then uh play it?"


def test_a_name_as_it_was_heard_is_looked_up(monkeypatch):
    """The model knows no channel "Mr Who's the Boss", and clicked "You" instead (13:28)."""
    assert hunt_for(BOSS).someones and hunt_for(BOSS).plays and hunt_for(BOSS).name == "Mr Who's the Boss"
    for kinds in (["loading", "channels", "videos"], ["videos", "videos", "videos"]):  # ads between the channels
        result, ran, calls = hunt(
            monkeypatch, BOSS, kinds, [rows("9d ago", "2w ago")], ["click 500 500\n", 'done "playing"\n'],
            creator=False, handle="Mrwhosetheboss",
        )  # fmt: skip
        assert ran[:2] == [
            'open "https://www.youtube.com/results?search_query=Mr+Who%27s+the+Boss&sp=EgIQAg%253D%253D"',
            'open "https://www.youtube.com/@Mrwhosetheboss/videos"',
        ]
        assert ran[2].startswith("click") and "Video 9d ago" in calls[0]["messages"][1].content


def test_the_newest_about_a_topic_is_the_models(monkeypatch):
    _, ran, calls = hunt(
        monkeypatch, "Find the latest funny cat video", ["videos"], [[]], ['done "x"\n'], creator=False
    )
    assert not ran and calls
    task = "Find the latest iPhone 18 video"
    _, ran, calls = hunt(monkeypatch, task, ["channels"], [[]], ['done "x"\n'], creator=False, handle="TechSpurt")
    assert len(ran) == 2 and "search_query=latest+iPhone+18" in ran[-1] and "@TechSpurt" not in str(ran) and calls
    task = "Find the most recent Mr Who's the Boss video"
    _, ran, _ = hunt(
        monkeypatch, task, ["channels", "videos"], [rows("9d ago")], creator=False, handle="Mrwhosetheboss"
    )
    assert ran[-1] == 'open "https://www.youtube.com/@Mrwhosetheboss/videos"'


@pytest.mark.parametrize("shows, calls", [("yes", 0), ("ad", 0), ("no", 1)])
def test_the_video_is_clicked_by_its_title_and_looked_at(monkeypatch, shows, calls):
    """The 4B wrote a click that could not be read, and then doubted the video that played."""
    import qwenfall.brain.loop as loop

    names = []

    async def find(_eyes, name, frame):
        names.append(name)
        return frame.width // 2, frame.height // 4

    async def youtube_video(*_):
        return shows

    real = loop.Brain.__init__
    monkeypatch.setattr(loop.Brain, "__init__", lambda self, *a, **kw: real(self, *a, **{**kw, "eyes": object()}))
    monkeypatch.setattr(loop, "find", find)
    monkeypatch.setattr(loop, "youtube_video", youtube_video)
    result, ran, asked = hunt(
        monkeypatch, BOSS, ["channels", "videos"], [rows("9d ago", "2w ago")], ['done "model"\n'],
        creator=False, handle="Mrwhosetheboss",
    )  # fmt: skip
    assert names[0] == 'the thumbnail of the video "Video 9d ago"' and ran[2].startswith("click")
    assert len(asked) == calls and result.summary == ("model" if calls else "Playing: Video 9d ago")


def test_whether_more_is_asked_for_than_playing():
    for task in (BOSS, "Play the most recent Mr. Beast video", "Find his latest video and watch it."):
        assert only_plays(task), task
    for task in ("Play the latest MrBeast video and like it", "Play his latest video and then open Notes"):
        assert not only_plays(task), task


def test_again_skips_again(monkeypatch):
    """ "Again." and "Yeah." went to the 4B, which scrolled over and over (13:40)."""
    said = [
        "Can you skip thirty seconds?",
        "Again.",
        "Yeah.",
        "another minute",
        "go back ten seconds",
        "once more please",
    ]
    sent = skips(monkeypatch, said, ["yes"] * 6)
    assert [x for x in sent if x.startswith("press")] == [
        "press l x3", "press l x3", "press l x3", "press l x6", "press j", "press j",
    ]  # fmt: skip


def test_again_means_the_last_thing_that_was_done(monkeypatch):
    sent = skips(monkeypatch, ["skip 30 seconds", "Close the tab that is open here", "Again."], ["yes"])
    assert [x for x in sent if x.startswith("press")] == ["press l x3"]


def test_what_asks_for_another_skip():
    last = (100.0, Skip(30, by=True))
    for text in (
        "Again.",
        "again please",
        "Do it again",
        "one more time",
        "Yeah, again.",
        "Keep going.",
        "skip again",
        "more",
    ):
        assert skip_again(text, last, 110.0) == last[1], text
    assert skip_again("Yeah.", last, 110.0) == last[1] and skip_again("Yeah.", last, 120.0) is None
    assert skip_again("30 more seconds", (100.0, Skip(-10, by=True)), 110.0) == Skip(-30, by=True)
    assert skip_again("Yeah.", (100.0, Skip(300)), 110.0) is None  # "skip to 5:00": once is enough
    for text in ("play it again later", "what is this?", "open it again in Safari", "no"):
        assert skip_again(text, last, 110.0) is None, text
    assert skip_again("again", last, 500.0) is None and skip_again("again", None, 1.0) is None


def test_words_that_ask_for_nothing():
    for text in ("Yeah.", "Uh, okay.", "yes"):
        assert _NO_REQUEST.fullmatch(text), text
    for text in ("Again.", "Yeah, open Notes", "Thanks", "hello", "undo"):
        assert not _NO_REQUEST.fullmatch(text), text


@pytest.mark.parametrize("asked, starts", [(False, False), (True, True)])
def test_a_spoken_yeah_starts_nothing_unless_it_is_an_answer(monkeypatch, asked, starts):
    as_brain_host(monkeypatch, "macos")

    class STT:
        async def transcribe(self, *_):
            return "Yeah."

    monkeypatch.setattr("qwenfall.server.session.make_stt", lambda *_: STT())
    monkeypatch.setattr("qwenfall.server.session.heard_speech", lambda *_: True)

    async def run():
        async with client("drive", platform="macos", drive_consent=True) as (ws, s):
            started, events = [], []

            async def start(text, user=False):
                started.append(text)

            async def emit(kind, **data):
                events.append((kind, data.get("message", "")))

            monkeypatch.setattr(s, "start", start)
            monkeypatch.setattr(s, "emit", emit)
            s.expects_reply = asked
            await s.listen(b"\0\0" * 24000)
            assert bool(started) == starts
            assert starts or events[-1] == ("error", "I only heard “Yeah.” Tell me what to do.")

    asyncio.run(run())


@pytest.mark.parametrize(
    "said, name, how",
    [
        ("Can you go on YouTube and find me Mr. Who's the Boss first video?", "Mr. Who's the Boss", "first"),
        ("play the oldest MrBeast video", "MrBeast", "first"),
        ("Play the first video by Ryan Trahan", "Ryan Trahan", "first"),
        ("go to MrBeast's channel and play his first video", "MrBeast", "first"),
        ("Play Mark Rober's most viewed video on YouTube", "Mark Rober", "top"),
        ("Can you open up YouTube and then pull up Mr. Beast? New video.", "Mr. Beast", "new"),
        ("I have YouTube open right now. Can you find Skeppy's latest video?", "Skeppy", "new"),
    ],
)
def test_first_most_viewed_and_new(said, name, how):
    from qwenfall import instant

    found = hunt_for(said)
    assert (found.name, found.age.how) == (name, how) and instant.match(said, platform="macos", app="Orion") is None


@pytest.mark.parametrize(
    "said",
    [
        "Can you uh start playing the first video on this page?", "search for MrBeast and play the first video that pops up",
        "look up Skeppy and play the first video", "Open a new tab and find a MrBeast video", "find me a New York video on YouTube",
        "play the first three MrBeast videos", "click on the first MrBeast video", "play the first video in my playlist",
    ],
)  # fmt: skip
def test_the_first_in_a_list_is_not_the_first_ever(said):
    found = hunt_for(said)
    assert found is None or not found.name


@pytest.mark.parametrize("ordered", [True, False])
def test_oldest_is_pressed_before_the_list_is_read(monkeypatch, ordered):
    import qwenfall.brain.loop as loop

    names = []

    async def find(_eyes, name, frame):
        names.append(name)
        return 480, 566

    real = loop.Brain.__init__
    monkeypatch.setattr(loop.Brain, "__init__", lambda self, *a, **kw: real(self, *a, **{**kw, "eyes": object()}))
    monkeypatch.setattr(loop, "find", find)
    monkeypatch.setattr("qwenfall.brain.steps.same_picture", lambda *_: False)
    ages = ("15y ago", "14y ago", "13y ago") if ordered else ("3d ago", "2w ago", "1mo ago")
    _, ran, calls = hunt(
        monkeypatch, "find the first video by Ryan Trahan", ["videos", "videos"], [rows(*ages)], ['done "x"\n']
    )
    assert ran[0].startswith("open") and ran[1].startswith("click") and names == ['the button "Oldest"']
    assert bool(calls) is not ordered  # a list that is not the oldest first is no answer


@pytest.mark.parametrize(
    "said, name, nth",
    [
        ("Can you uh start playing the first video on this page?", "", 1), ("click on the second video", "", 2),
        ("press on the first video that pops up", "", 1), ("Can you find me a funny video to watch on YouTube?", "funny", 0),
        ("find me a video about black holes and play it", "black holes", 0), ("play some lofi on youtube", "some lofi", 0),
        ("Can you play Mr. Who's the Boss phone awards 2026 on YouTube?", "Mr. Who's the Boss phone awards 2026", 0),
        ("open YouTube and play a video about black holes", "black holes", 0),
    ],
)  # fmt: skip
def test_a_video_to_pick(said, name, nth):
    found = pick_for(said)
    assert (found.name, found.nth) == (name, nth)


@pytest.mark.parametrize(
    "said",
    ["Play the video.", "play it on YouTube", "play the next video", "find a video on my desktop", "play a song on YouTube", "watch a video on YouTube",
     "play MrBeast on YouTube and skip to five minutes", "open the first video and tell me how many views it has", "play my wedding video"],
)  # fmt: skip
def test_no_video_to_pick(said):
    assert pick_for(said) is None


def test_the_result_that_was_named():
    titles = ["I bought a phone", "Smartphone Awards 2025", "Smartphone Awards 2026!", "Unboxing"]
    assert best_title("the smartphone awards 2026", titles) == 2 and best_title("funny", titles) == 0


@pytest.mark.parametrize(
    "said, lines",
    [("play the first video on this page", 1), ("play the third video on this page", 1), ("play a funny cat video", 2)],
)
def test_picking_takes_one_click(monkeypatch, said, lines):
    import qwenfall.brain.loop as loop

    names = []

    async def find(_eyes, name, frame):
        names.append(name)
        return 480, 566

    async def youtube_video(*_):
        return "yes"

    real = loop.Brain.__init__
    monkeypatch.setattr(loop.Brain, "__init__", lambda self, *a, **kw: real(self, *a, **{**kw, "eyes": object()}))
    monkeypatch.setattr(loop, "find", find)
    monkeypatch.setattr(loop, "youtube_video", youtube_video)
    _, ran, calls = hunt(monkeypatch, said, ["videos"], [rows("3d ago", "2w ago", "1mo ago", "2mo ago")])
    assert len(ran) == lines and ran[-1].startswith("click") and not calls and len(names) == 1


def test_a_topic_may_have_and_and_it():
    """19 December, 16:25: the request went to the model, which clicked beside the videos for ten turns."""
    found = pick_for("Play me a video about the Mona Lisa and how it was created on YouTube.")
    assert found.name == "the Mona Lisa and how it was created"
    assert pick_for("Play a video about Tom and Jerry").name == "Tom and Jerry"
    assert pick_for("I want to watch a YouTube video on how to tie a tie").name == "how to tie a tie"
    for said in (
        "play a video about cats and then like it",
        "play a video about dogs and tell me what it says",
        "play a video about cats and skip to 5 minutes",
    ):
        assert pick_for(said) is None and not wants_some_video(said)


@pytest.mark.parametrize(
    "said",
    [
        "play me the video where MrBeast gives away an island",
        "Pull up YouTube and play me something about World War 2, like a documentary video",
    ],
)
def test_other_wordings_only_need_the_search_words(monkeypatch, said):
    assert pick_for(said) is None and wants_some_video(said)

    class Model:
        def __init__(self, reply):
            self.reply = reply

        async def stream(self, *a, **kw):
            yield self.reply

    words = " ".join(said.split()[-3:])
    assert asyncio.run(words_to_search(Model(f'"{words}"'), said)) == words
    assert asyncio.run(words_to_search(Model("something the user never said"), said)) == ""


@pytest.mark.parametrize(
    "said",
    [
        "Play the video.",
        "play this video",
        "play the next video",
        "stop playing the video",
        "how do I play a video on YouTube",
        "play some music on youtube",
    ],
)
def test_no_search_for_these(said):
    assert not wants_some_video(said)
