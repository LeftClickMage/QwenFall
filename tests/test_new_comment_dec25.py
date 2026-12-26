"""25 December, 20:51: "Write me a comment that says this is a very cool experience, but do not press send." was typed at the
page. Letters are shortcuts there, the space bar scrolled past the comments, and "Done" was said of an empty box."""

import asyncio
from types import SimpleNamespace

import pytest

from qwenfall.brain import comments, steps
from qwenfall.brain.loop import Brain
from qwenfall.commands import NORM1000, parse_line
from qwenfall.types import Frame

SAID = "Write me a comment that says this is a very cool experience, but do not press send."
COOL = "This is a very cool experience"


@pytest.mark.parametrize(
    ("said", "text", "posts"),
    [
        (SAID, COOL, False),
        ("Can you write a comment saying great video?", "Great video", False),
        ("Leave a comment on this video that says I love the music", "I love the music", False),
        ("Write a comment that says nice work and post it", "Nice work", True),
        ("Post a comment that says first!", "First!", True),
        ("post a comment that says hello from Ohio but don't send it yet", "Hello from Ohio", False),
        ('Comment "so good" on this video', "So good", False),
        ("Type best video ever in the comments", "Best video ever", False),
        ("Write \u201cWhat camera is that?\u201d in the comment section, then press comment", "What camera is that?", True),
        ("Comment that the lighting looks great", "The lighting looks great", False),
        ("Go to the comments and write a comment that says thanks for this, but I'll post it myself", "Thanks for this", False),
        ("Write a comment that says you should post more videos", "You should post more videos", False),
        ("Add a comment: loved the ending please", "Loved the ending", False),
    ],
)
def test_what_it_is_to_say(said, text, posts):
    c = comments.new_comment(said)
    assert (c.text, c.posts, c.what) == (text, posts, "")


@pytest.mark.parametrize(
    ("said", "what", "posts"),
    [("Write a nice comment", "a nice comment", False), ("write me a comment about how good the editing is", "a comment about how good the editing is", False),
     ("Post a funny comment about his hat", "a funny comment about his hat", True), ("Write a comment thanking him for the tutorial, but don't post it", "a comment thanking him for the tutorial", False)],
)  # fmt: skip
def test_a_comment_that_is_only_described(said, what, posts):
    c = comments.new_comment(said)
    assert (c.text, c.what, c.posts) == ("", what, posts)


@pytest.mark.parametrize(
    "said",
    ["Delete my comment", "Read me the comments", "Reply to the comment that says hello", "Show the newest comments", "What do the comments say?", "Find the comment that says first", "Scroll to the comments",
     "Write a comment in my code that says todo", "Like the top comment", "Write a comment on GitHub that says looks good", "write a note that says hello", "Summarize the comments", "Remove the comment that says nice",
     "Can you delete the comment that says this video is hilarious?", "turn off comments", "write a comment"],
)  # fmt: skip
def test_no_new_comment(said):
    assert comments.new_comment(said) is None


VIDEO = "https://www.youtube.com/watch?v=abc"
H, W = 900, 1440


def el(role, title, x, y, w, h, **kw):
    return dict(role=role, title=title, x=x, y=y, w=w, h=h, enabled=True, **kw)


class Page(steps.Steps):
    """A video page whose box for comments is at `y`; it takes the keys after `misses` clicks."""

    def __init__(self, task=SAID, y=1900, at=0, misses=0, off=False, page=VIDEO, takes=True, there="", replies="So calm and well made.", less=False):
        async def stream(*a, **k):
            yield replies

        self.task, self.eyes, self.table, self.space = task, object(), None, NORM1000
        self.provider = SimpleNamespace(brief=True, name="test", stream=stream)
        self.cfg = SimpleNamespace(dry_run=False, guide=False)
        self.frame = Frame(b"", W, H, 0.0)
        self.ring = SimpleNamespace(newest=lambda: self.frame)
        self._page, self.y, self.at, self.misses, self.off, self.takes = page, y, at, misses, off, takes
        self._asks, self.less = None, less
        self._screens, self._clicks, self._ran, self.ran = 0, [], [], []
        self.open, self.focus, self.box, self.posted, self.letters = bool(there), False, there, [], ""

    def frontmost_app(self):
        return "Zen"

    def _stopping(self):
        return False

    def _log(self, *a, **k):
        pass

    def _in_text_field(self):
        return self.focus

    async def _controls_now(self, _frame):
        out = [{**el("AXSlider", "Seek", 20, 850, 1400, 8), "value": "12 of 843"}]
        if not self.off and self.at > 300:  # they load once the page is scrolled
            out += [el("AXTextArea", "Add a comment...", 200, self.y, 600, 30, value=self.box)] if self.open else [{**el("AXTextField", "", 200, self.y, 110, 17), "value": "Add a comment..."}]
            out += [el("AXButton", "Cancel", 600, self.y + 50, 80, 36), el("AXButton", "Comment", 700, self.y + 50, 90, 36)] if self.open else []
        out += [el("AXButton", "Comment", 100, self.y + 900, 90, 36)]
        return [o for o in ({**o, "y": o["y"] - self.at} for o in out) if 0 < o["y"] < H]

    async def page_text(self):
        return ["Title", *(["Comments are turned off. Learn more"] if self.off else [])], ["Dislike this video", *(["Show less"] if self.less else [])]

    async def go(self):
        for turn in range(1, 40):
            written = await self._write_comment(self.frame, turn)
            if not written:
                return ""
            for line in written.split("\n"):
                self.ran.append(line)
                cmd = parse_line(line)
                self._ran.append(cmd)
                if cmd.verb in ("done", "say"):
                    return line
                self.act(cmd)
        raise AssertionError(self.ran)

    def act(self, cmd):
        if cmd.verb == "scroll":
            self.at = max(0, self.at + cmd.args["dy"])
        elif cmd.verb == "type":
            if self.focus:
                self.box = (self.box if self.box and self.letters != "all" else "") + (cmd.args["text"] if self.takes else "")
            else:
                raise AssertionError("typed at the page")
        elif cmd.verb == "press":
            assert self.focus and cmd.raw == "press cmd+a"
            self.letters = "all"
        elif cmd.verb == "click":
            x, y = cmd.args["x"] * W / 1000, cmd.args["y"] * H / 1000 + self.at
            if self.open and 700 <= x <= 790 and self.y + 50 <= y <= self.y + 86:
                self.posted, self.box, self.open, self.focus = [*self.posted, self.box], "", False, False
            elif self.y - 2 <= y <= self.y + 32:
                self.misses -= 1
                if self.misses < 0:
                    self.open = self.focus = True


def go(**kw):
    page = Page(**kw)
    return asyncio.run(page.go()), page


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    until = steps.Steps._until
    monkeypatch.setattr(steps.Steps, "_until", lambda self, look, s: until(self, look, min(s, 0.05)))


@pytest.mark.parametrize(("y", "at"), [(1100, 0), (1900, 0), (4000, 0), (1900, 6000)])
@pytest.mark.parametrize("misses", [0, 1])
def test_it_goes_to_the_box_and_posts_nothing(y, at, misses):
    end, page = go(y=y, at=at, misses=misses)
    assert end == f'done "It is in the box, and not posted: {COOL}"', page.ran
    assert page.box == COOL and not page.posted and 0 < page.y - page.at < H


def test_under_an_open_description():
    """26 December, on a real page: the transcript was read before, so the long description was open, with chapters under it."""
    end, page = go(y=9000, less=True)
    assert end == f'done "It is in the box, and not posted: {COOL}"' and page.box == COOL and not page.posted
    assert "did not find the box" in go(y=9000)[0]


def test_it_is_posted_when_that_was_asked():
    end, page = go(task="Write a comment that says nice work and post it")
    assert end == 'done "Posted: Nice work"' and page.posted == ["Nice work"]


def test_nothing_is_typed_when_the_box_never_takes_the_keys():
    end, page = go(misses=9)
    assert end.startswith("say") and "typed nothing" in end and not [r for r in page.ran if r.startswith(("type", "press"))]


def test_no_box_no_text():
    end, page = go(off=True)
    assert "turned off" in end and not [r for r in page.ran if r.startswith("type")]


def test_what_is_not_in_the_box_is_not_called_done():
    end, _ = go(takes=False)
    assert end.startswith("say") and "do not see it" in end


def test_a_draft_of_the_user_stays():
    end, page = go(there="My own words about it")
    assert "I left it as it is" in end and page.box == "My own words about it"
    page = Page(there="My own words about it")
    page.last_posted = "My own words about it"  # what QwenFall typed the time before
    assert asyncio.run(page.go()).startswith('done "It is in the box') and page.box == COOL
    assert go(there=COOL)[1].box == COOL


def test_the_words_come_from_the_model_when_only_described():
    end, page = go(task="Write a nice comment")
    assert page.box == "So calm and well made."


def test_only_on_a_video():
    assert go(page="https://www.example.com/")[0] == ""


@pytest.mark.parametrize(
    ("page", "role", "held"),
    [(VIDEO, "AXWebArea", True), (VIDEO, "AXTextField", False), (VIDEO, "", False), ("https://www.example.com/", "AXWebArea", False), ("https://www.youtube.com/", "AXButton", True)],
)
def test_a_model_does_not_type_at_youtubes_page(page, role, held):
    b = SimpleNamespace(client_focus=lambda: {"role": role} if role else None, provider=SimpleNamespace(brief=True), cfg=SimpleNamespace(dry_run=False), _page=page, _held_keys=0)
    assert Brain._types_shortcuts(b, parse_line('type "very cool"')) is held
    assert not Brain._types_shortcuts(b, parse_line("press return"))
    b._held_keys = 3
    assert not Brain._types_shortcuts(b, parse_line('type "very cool"'))
