"""25 December, the owner: "Like and dislike the video should be instant commands if possible. If the bot cannot find the
instant like / dislike button, then use the model to find it." The buttons as Zen and Safari's engine list them."""

import asyncio
import time
from types import SimpleNamespace

import brain_host
import pytest

from qwenfall import instant, likes
from qwenfall.config import Config
from qwenfall.server.session import Session
from qwenfall.types import Frame


def want(said, app="Zen"):
    found = instant.match(said, platform="macos", app=app)
    return found.text if found and found.kind == "video" else None


@pytest.mark.parametrize(
    ("kind", "said"),
    [("like", x) for x in ("Like the video.", "like this video", "Can you like this video for me?", "Give this video a like", "thumbs up this video", "Hit the like button", "press like",
                           "Please like it", "leave a like on this video", "smash that like button", "Could you give it a thumbs up?", "Drop a like", "I want you to like this video")]
    + [("dislike", x) for x in ("Dislike this video", "dislike it please", "give it a thumbs down", "Hit the dislike button", "Can you dislike the video?", "thumbs down this video")]
    + [("unlike", x) for x in ("Unlike this video", "unlike", "remove my like", "take my like back", "Take back my like", "undo the like", "remove the like from this video", "un-like it")]
    + [("undislike", x) for x in ("remove my dislike", "undo the dislike", "take the dislike off", "undislike this video", "Take away my thumbs down")],
)  # fmt: skip
def test_what_is_asked(kind, said):
    assert want(said) == kind and want(said, "Notes") is None


@pytest.mark.parametrize(
    "said",
    ["find videos like this one", "show me a video like this", "I like this video", "I don't like this video", "Does he like this video?", "play something like this video", "What do you like about this video?",
     "make it like this", "like this comment", "Like this video and subscribe", "How many likes does this video have?", "I'd like this video in full screen", "it looks like this video is over", "open my liked videos",
     "tell him I like it", "Can you like, pause the video?", "write a comment that says I like this video", "Would he like this video", "search for thumbs up", "like", "go back like ten seconds", "why did people dislike this video"],
)  # fmt: skip
def test_what_is_not(said):
    assert want(said) not in likes.KINDS


W, H = 1568, 1018


class Page:
    """A video page: the buttons are at `y` of the page, the window shows it from `at` on."""

    def __init__(self, y, at=0, like="0", dislike="0", takes=True, player=True):
        self.y, self.at, self.values, self.takes, self.player, self.pressed, self.ran = y, at, {"like": like, "dislike": dislike}, takes, player, [], []

    def controls(self):
        el = lambda role, title, x, y, w, h, **kw: dict(role=role, title=title, x=x, y=y - self.at, w=w, h=h, enabled=True, **kw)  # noqa: E731
        return [
            el("AXSlider", "Seek slider", 20, 980, 1400, 8, value="12 of 843"), el("AXButton", "Pause (k)", 20, 990, 30, 24),
            el("AXCheckBox", "like this video along with 19,596 other people", 859, self.y, 91, 36, value=self.values["like"]),
            el("AXCheckBox", "Dislike this video", 950, self.y, 57, 36, value=self.values["dislike"]),
            el("AXCheckBox", "Like this comment along with 3 other people", 300, self.y + 700, 40, 30, value="0"),
        ][0 if self.player else 1 :]  # fmt: skip

    def shown(self):
        return [el for el in self.controls() if 0 < el["y"] + el["h"] and el["y"] < H]

    def run(self, line):
        self.ran.append(line)
        verb, *rest = line.split()
        if verb == "scroll":
            self.at = max(0, self.at + int(rest[3]))
        elif verb == "click":
            x, y = int(rest[0]), int(rest[1])
            hit = next(el for el in self.controls() if el["role"] == "AXCheckBox" and el["x"] <= x < el["x"] + el["w"] and el["y"] <= y < el["y"] + el["h"])
            kind = "dislike" if hit["title"].startswith("Dis") else "like"
            self.pressed.append(kind)
            if self.takes and self.values[kind] != "":
                self.values[kind] = "0" if self.values[kind] == "1" else "1"
                if self.values[kind] == "1":
                    self.values["like" if kind == "dislike" else "dislike"] = "0"


def go(monkeypatch, tmp_path, said, page, form=True):
    brain_host.as_brain_host(monkeypatch, "macos")
    errors, planned = [], []

    async def quiet(*_a, **_k):
        pass

    async def emit(kind, **data):
        if kind == "error":
            errors.append(data["message"])

    s = Session(Config(provider="fake", decider="fake", data_dir=str(tmp_path)), ws=SimpleNamespace(send=quiet))
    s.platform, s.mode, s.state["frontmost_app"] = "macos", "drive", "Zen"
    s.capabilities = {"ax.query", *(["ax.form"] if form else [])}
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

    async def plan(b, t, *_):
        planned.append(t.title)

    class Direct:
        def __init__(self):
            self.timings, self.confirmed, self.interrupted, self.cfg = [], [], asyncio.Event(), SimpleNamespace(guide=False)

        async def raw(self, lines, browser=""):
            for line in lines:
                page.run(line)
                self.timings.append(SimpleNamespace(extra={"verdict": "allow"}))

    s.controls, s.whole_page, s.page_text, s.plan, s.direct_brain = controls, whole, text, plan, lambda *_: Direct()

    async def run():
        await s.start(said, user=True)
        await s.job

    asyncio.run(run())
    return errors, planned


@pytest.mark.parametrize("form", [True, False])
@pytest.mark.parametrize(("y", "at"), [(720, 0), (1046, 0), (1046, 2500), (1500, 0)])
def test_it_is_pressed_once_and_the_page_is_where_it_was(monkeypatch, tmp_path, form, y, at):
    page = Page(y, at)
    errors, planned = go(monkeypatch, tmp_path, "Like this video", page, form)
    assert not errors and not planned and page.pressed == ["like"] and page.values == {"like": "1", "dislike": "0"}
    assert page.at == (at if form else 0)
    assert y != 720 or [line.split()[0] for line in page.ran] == ["click"]


@pytest.mark.parametrize(
    ("said", "like", "dislike", "presses", "says"),
    [("Like this video", "1", "0", [], "like this video already"), ("Dislike it", "1", "0", ["dislike"], ""), ("Dislike it", "0", "1", [], "dislike this video already"),
     ("Take my like back", "1", "0", ["like"], ""), ("Take my like back", "0", "0", [], "no like of yours"), ("remove my dislike", "0", "1", ["dislike"], "")],
)  # fmt: skip
def test_only_when_it_is_not_so_already(monkeypatch, tmp_path, said, like, dislike, presses, says):
    page = Page(1046, like=like, dislike=dislike)
    errors, planned = go(monkeypatch, tmp_path, said, page)
    assert page.pressed == presses and not planned and page.at == 0
    assert says in errors[0] if says else not errors


def test_it_says_when_youtube_did_not_take_it(monkeypatch, tmp_path):
    monkeypatch.setattr(Session, "LIKE_WAIT_S", 0.3)
    page = Page(720, takes=False)
    errors, _ = go(monkeypatch, tmp_path, "Like this video", page)
    assert page.pressed == ["like"] and "signed in" in errors[0]


def test_the_model_looks_for_it_where_the_page_names_no_button(monkeypatch, tmp_path):
    page = Page(720)
    page.controls = lambda: []
    errors, planned = go(monkeypatch, tmp_path, "Like this video", page)
    assert planned == ["Like this video"] and not errors and not page.ran
    page = Page(720, like="")  # a button that does not say whether it is pressed in
    assert go(monkeypatch, tmp_path, "Like this video", page)[1] == ["Like this video"] and not page.ran
