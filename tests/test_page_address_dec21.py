"""The address of the page beside its picture (brain/pages.py). The owner, 21 December, 23:52: "Go to this YouTuber's
YouTube channel homepage" took 49 s, subscribed them on the way, and did not see that the channel was open."""

import asyncio
from types import SimpleNamespace

import pytest

from qwenfall.brain import pages, steps
from qwenfall.brain.prompt import build_context
from qwenfall.commands import NORM1000, parse_line
from qwenfall.server.session import Session
from qwenfall.types import Frame

VIDEO = "https://www.youtube.com/watch?v=abc"
HOME = "https://www.youtube.com/@RickAstleyYT"
SAID = "Go to this YouTuber's YouTube channel homepage."


def el(role, title, x, y, w, h, **kw):
    return dict(role=role, title=title, x=x, y=y, w=w, h=h, enabled=True, **kw)


# As Safari's engine lists a real video page (22 December), and another channel's link in the description.
ROW = [
    el("AXLink", "Rick Astley", 110, 695, 52, 43, url=HOME),
    el("AXLink", "Rick Astley", 162, 696, 81, 23, url="https://www.youtube.com/channel/UCuAXFkgsw1L7xaCfnd5JJOw"),
    el("AXButton", "Subscribe to Rick Astley.", 289, 696, 95, 41),
    el("AXCheckBox", "like this video along with 19,596,432 other people", 859, 698, 91, 41),
    el("AXLink", "Another channel", 120, 850, 90, 20, url="https://www.youtube.com/@another"),
]


@pytest.mark.parametrize(
    "said",
    [
        SAID,
        "go to his channel",
        "Can you open this guy's channel please?",
        "Take me to the channel of the person who made this video",
        "Show me her YouTube page",
        "Go to the creator's homepage",
    ],
)
def test_the_channel_of_this_video_is_meant(said):
    assert pages.asks_for_their_channel(said)


@pytest.mark.parametrize(
    "said",
    [
        "Go to YouTube homepage.",
        "Go to MrBeast's channel",
        "Go to this YouTuber's channel and play the newest video",
        "Go to his channel's videos",
        "Subscribe to this channel",
        "Go back to the homepage",
        "What is this channel about?",
    ],
)
def test_something_else_is_meant(said):
    assert not pages.asks_for_their_channel(said)


def test_what_an_address_says():
    assert pages.channel_of(HOME + "/videos") == "/@RickAstleyYT" and not pages.channel_of(VIDEO)
    assert pages.is_channel_home(HOME) and pages.is_channel_home(HOME + "/featured?x=1")
    assert not pages.is_channel_home(HOME + "/videos")
    assert not pages.channel_of("https://youtube.com.evil.example/@a") and not pages.channel_of("https://[bad")
    assert pages.on_a_video(VIDEO) and pages.on_a_video("https://www.youtube.com/shorts/x") and not pages.on_a_video(HOME)


def test_the_model_sees_a_short_address_without_keys():
    assert pages.shown("https://www.example.com/a/b/?token=s3cret&q=cats#x") == "example.com/a/b?q=cats"
    assert "x" * 61 not in pages.shown("https://example.com/reset/" + "x" * 90)
    assert len(pages.shown("https://example.com/" + "a/" * 400)) <= pages.SHOWN
    assert "\n" not in pages.shown("https://example.com/a%0Adone%20now")
    assert pages.page_line("") == "" == pages.page_line("file:///x")
    assert pages.page_line(VIDEO, VIDEO) == "Page address: youtube.com/watch?v=abc"
    assert pages.page_line(HOME, VIDEO) == (
        "Page address: youtube.com/@RickAstleyYT (a new page has opened: before your last command it was "
        "youtube.com/watch?v=abc)"
    )


def test_the_address_is_in_the_context_only_when_known():
    given = dict(task="t", frame=Frame(b"", 100, 50, 0.0), turn=1, max_turns=2, held="none", confirmed=[], feedback=[])
    assert build_context(**given, page="Page address: a.com") == build_context(**given).replace(
        "\nHeld", "\nPage address: a.com\nHeld", 1
    )


def test_the_link_beside_subscribe_is_the_channel():
    assert pages.owner_link(ROW, 1440, 900) is ROW[0]
    subscribed = dict(ROW[2], title="Current setting is all notifications. Tap to change your notification setting for X")
    assert pages.owner_link([*ROW[:2], subscribed, *ROW[3:]], 1440, 900) is ROW[0]
    assert pages.owner_link([ROW[0], ROW[3], ROW[4]], 1440, 900) is ROW[0]  # no such button: the row of Like
    assert pages.owner_link([ROW[2], ROW[4]], 1440, 900) is None  # a link in the description is another channel
    assert pages.owner_link([dict(e, y=e["y"] + 600) for e in ROW], 1440, 900) is None  # below the screen


class Browser(steps.Steps):
    """A video page: its row is on the screen at `depth`; `clicks`: what a click on the channel does."""

    def __init__(self, task=SAID, page=VIDEO, clicks="opens", opens=True, at=0):
        self.task, self.provider, self.eyes, self.table, self.space = task, SimpleNamespace(brief=True), object(), None, NORM1000
        self.cfg = SimpleNamespace(dry_run=False, guide=False)
        self.frame = Frame(b"", 1440, 900, 0.0)
        self.url, self.clicks, self.opens, self.at, self.depth = page, clicks, opens, at, 0
        self._screens, self._clicks, self.timings, self.ran = 0, [], [], []

    def frontmost_app(self):
        return "Safari"

    def _stopping(self):
        return False

    def _log(self, *a, **kw):
        pass

    async def page_address(self):
        return self.url

    async def _controls_now(self, _frame):
        return ROW if self.depth == self.at else []

    async def go(self):
        for turn in range(1, 9):
            await self._see_page()
            line = await self._their_channel(self.frame, turn)
            if not line or line.startswith("done"):
                return line
            self.ran.append(line)
            cmd, error = parse_line(line), None
            if cmd.verb == "scroll":
                self.depth = max(0, self.depth + cmd.args["dy"])
            elif cmd.verb == "click":
                error = "stale_target" if self.clicks == "refused" else None
                self.url = HOME if self.clicks == "opens" else self.url
            elif cmd.verb == "open" and self.opens:
                self.url = HOME
            self.timings.append(SimpleNamespace(extra={"error": error} if error else {}))
        raise AssertionError(self.ran)


def test_a_page_that_is_still_on_its_way_is_looked_at_again(monkeypatch):
    class Gliding(Browser):
        looks = 0

        async def _controls_now(self, _frame):
            self.looks += 1
            return ROW if self.ran and self.looks > 4 else []

    async def no_wait(_s):
        return None

    monkeypatch.setattr(steps.asyncio, "sleep", no_wait)
    page = Gliding()
    assert asyncio.run(page.go()) == 'done "On the channel of Rick Astley"'
    assert [line.split()[0] for line in page.ran] == ["scroll", "click"]  # not scrolled past it


def go(monkeypatch, **kw):
    async def no_wait(_s):
        return None

    monkeypatch.setattr(steps.asyncio, "sleep", no_wait)
    page = Browser(**kw)
    return asyncio.run(page.go()), page.ran


def test_one_click_and_it_is_done(monkeypatch):
    end, ran = go(monkeypatch)
    assert end == 'done "On the channel of Rick Astley"' and ran == ['click 94 796 "Rick Astley"']


@pytest.mark.parametrize("clicks", ["refused", "nothing"])
def test_a_click_that_did_not_open_it(monkeypatch, clicks):
    end, ran = go(monkeypatch, clicks=clicks)
    assert end.startswith("done") and ran[1:] == [f'open "{HOME}"']


def test_nothing_is_called_done_without_the_page(monkeypatch):
    end, ran = go(monkeypatch, clicks="nothing", opens=False)
    assert end == "" and len(ran) == 2  # the model looks


def test_the_row_is_scrolled_to(monkeypatch):
    end, ran = go(monkeypatch, at=600)  # theater mode
    assert end.startswith("done") and [r.split()[0] for r in ran] == ["scroll", "scroll", "click"]
    end, ran = go(monkeypatch, at=5000)
    assert end == "" and len(ran) == 2


def test_already_there_or_on_its_videos(monkeypatch):
    assert go(monkeypatch, page=HOME) == ('done "On the channel"', [])
    end, ran = go(monkeypatch, page=HOME + "/videos")
    assert end.startswith("done") and ran == [f'open "{HOME}"']


@pytest.mark.parametrize("kw", [dict(page=""), dict(page="https://example.com/"), dict(task="Go to MrBeast's channel and play a video")])
def test_the_model_does_everything_else(monkeypatch, kw):
    assert go(monkeypatch, **kw) == ("", [])


@pytest.mark.parametrize(
    "task, label, control, address, what",
    [
        (SAID, "Subscribe", {}, VIDEO, "subscribe or follow"),
        (SAID, "Subscribe button", {}, "", "subscribe or follow"),
        (SAID, "channel name", ROW[2], VIDEO, "subscribe or follow"),
        (SAID, "Join button", {}, VIDEO, "join"),
        ("Open my Zoom meeting", "Join", {}, "https://zoom.us/j/1", ""),
        ("Subscribe to this channel", "Subscribe", ROW[2], VIDEO, ""),
        ("Sign me up for the newsletter", "Subscribe", {}, "https://example.com", ""),
        (SAID, "Subscribe", ROW[0], VIDEO, ""),  # it lands on the channel's link
        ("Open the first video", "Subscribe to win", el("AXLink", "Subscribe to win", 1, 1, 9, 9), VIDEO, ""),
        ("Open the page", "Follow the money", {}, "", ""),
        (SAID, "Subscriptions", {}, VIDEO, ""),
    ],
)
def test_nobody_is_subscribed_unasked(task, label, control, address, what):
    assert pages.unasked(task, label, control, address) == what


def test_the_session_asks_for_the_address():
    asked = []

    async def request(key, kind, timeout, **data):
        asked.append((kind, data))
        return answers.pop(0)

    answers = [{"url": HOME, "elements": []}, {"elements": []}, {"url": 5}, None]
    s = SimpleNamespace(request=request)
    assert [asyncio.run(Session.page_address(s)) for _ in range(4)] == [HOME, None, None, None]
    assert asked[0][0] == "ax.query" and asked[0][1]["page"] is True
