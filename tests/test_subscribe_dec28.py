""" "Subscribe to this channel": YouTube's own button, once, only there, and only when it is plainly said (28 December)."""

import asyncio
import time
from types import SimpleNamespace

import brain_host
import pytest
from routes import route

from tantis import likes
from tantis.config import Config
from tantis.types import Frame
from tantis.server.session import Session

W, H = 1470, 956
VIDEO = "https://www.youtube.com/watch?v=abc"


@pytest.mark.parametrize("said", [
    "subscribe", "Subscribe to this channel.", "subscribe to the channel", "sub to this youtuber", "subscribe to him", "subscribe to their channel",
    "please subscribe for me", "hit subscribe", "smash that subscribe button", "can you subscribe to this channel", "subscribe to this channel on youtube",
])  # fmt: skip
def test_it_is_asked_for(said):
    assert likes.asked(said) == "subscribe"


@pytest.mark.parametrize("said", [
    "unsubscribe", "unsubscribe from this channel", "unsubscribe from this mailing list", "subscribe to the newsletter", "subscribe to MrBeast", "subscribe to Netflix",
    "click on the Subscribe button", "press subscribe", "should I subscribe", "how do I subscribe to this channel", "don't subscribe", "do not subscribe to them",
    "don't forget to subscribe", "make sure to hit subscribe", "is this channel worth it", "write subscribe to my channel", "type subscribe", "subscribe and like this video",
    "cancel my subscription", "subscribe to this calendar", "subscribe to premium", "tell them to subscribe", "am I subscribed to this channel", "subscriber count",
])  # fmt: skip
def test_look_alikes(said):
    assert likes.asked(said) != "subscribe"


def test_a_rule_reads_it_only_in_a_browser():
    assert route("subscribe to this channel")[:3] == ("instant", "video", "subscribe")
    assert route("subscribe to this channel", app="Mail") is None


class Channel:
    """A video page with its channel's button at `y`."""

    def __init__(self, name="Subscribe to Blender.", after="Unsubscribe from Blender.", y=720, more=()):
        self.name, self.after, self.y, self.more, self.at, self.ran = name, after, y, more, 0, []

    def controls(self):
        el = lambda title, x, y: dict(role="AXButton", title=title, x=x, y=y - self.at, w=90, h=36, enabled=True)  # noqa: E731
        return [el("Pause (k)", 20, 600), el(self.name, 300, self.y), *[el(n, 500, self.y) for n in self.more]]

    def shown(self):
        return [el for el in self.controls() if 0 < el["y"] + el["h"] and el["y"] < H]

    def run(self, line):
        self.ran.append(line)
        verb, *rest = line.split()
        if verb == "scroll":
            self.at = max(0, self.at + int(rest[3]))
        elif verb == "click":
            self.name = self.after


def go(monkeypatch, tmp_path, said, page, address=VIDEO):
    brain_host.as_brain_host(monkeypatch, "macos")
    errors, planned = [], []

    async def quiet(*_a, **_k):
        pass

    async def emit(kind, **data):
        if kind == "error":
            errors.append(data["message"])

    s = Session(Config(provider="fake", decider="fake", data_dir=str(tmp_path)), ws=SimpleNamespace(send=quiet))
    s.platform, s.mode, s.state["frontmost_app"] = "macos", "drive", "Zen"
    s.capabilities = {"ax.query", "ax.form"}
    s.emit, s.fresh, s.publish_tasks, s.label, s.scripted_ok = emit, quiet, quiet, quiet, lambda *_: True
    s.validate_mode = lambda *_: None
    s.ring.push(Frame(b"", W, H, time.monotonic()))
    s.ax_windows = [[0, 30, W, H - 30]]

    async def controls(_frame):
        return page.shown()

    async def whole(_frame):
        return page.controls()

    async def text():
        return ["Title"], [el["title"] for el in page.controls()]

    async def page_address():
        return address

    async def plan(b, t, *_):
        planned.append(t.title)

    class Direct:
        def __init__(self):
            self.timings, self.confirmed, self.interrupted, self.cfg = [], [], asyncio.Event(), SimpleNamespace(guide=False)

        async def raw(self, lines, browser=""):
            for line in lines:
                page.run(line)
                self.timings.append(SimpleNamespace(extra={"verdict": "allow"}))

    s.controls, s.whole_page, s.page_text, s.plan, s.direct_brain, s.page_address = controls, whole, text, plan, lambda *_: Direct(), page_address

    async def run():
        await s.start(said, user=True)
        await s.job

    asyncio.run(run())
    return errors, planned


@pytest.mark.parametrize("y", [720, 1200])
def test_the_button_is_pressed_once(monkeypatch, tmp_path, y):
    page = Channel(y=y)
    errors, planned = go(monkeypatch, tmp_path, "subscribe to this channel", page)
    assert not errors and not planned and [x.split()[0] for x in page.ran].count("click") == 1 and page.at == 0


def test_signed_out_it_says_that_it_did_not_take(monkeypatch, tmp_path):
    page = Channel(after="Subscribe to Blender.")
    errors, _ = go(monkeypatch, tmp_path, "subscribe", page)
    assert "did not take" in errors[0]


def test_subscribed_already_is_said_and_nothing_pressed(monkeypatch, tmp_path):
    page = Channel(name="Unsubscribe from Blender.")
    errors, planned = go(monkeypatch, tmp_path, "subscribe to this channel", page)
    assert page.ran == [] and not planned and "subscribed already" in errors[0]


@pytest.mark.parametrize(("page", "address"), [
    (Channel(name="Subscribe to our newsletter"), "https://example.com/post"),
    (Channel(), "https://youtube.com.example.com/watch?v=1"),
    (Channel(more=("Subscribe to Casey.",)), VIDEO),
    (Channel(name="Join"), VIDEO),
])  # fmt: skip
def test_anything_else_is_the_models(monkeypatch, tmp_path, page, address):
    errors, planned = go(monkeypatch, tmp_path, "subscribe", page, address)
    assert page.ran == [] and planned and not errors
