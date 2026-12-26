"""25 December, 20:49: "Can you go to this guy's YouTube channel?" was rewritten to "Mr Beast's YouTube channel" from the
requests before it, which no rule knew, and the newest video was played. And 20:46: "The transcript is in the description."
was known by no rule. Made-up people."""

import asyncio
from types import SimpleNamespace

import pytest

from qwenfall import reword
from qwenfall.brain import pages, steps, video_asks as va
from qwenfall.brain.videos import channel_search
from qwenfall.commands import parse_line
from qwenfall.server.session import Session
from test_page_address_dec21 import HOME, ROW, VIDEO, Browser, el


@pytest.mark.parametrize(
    ("said", "name"),
    [
        ("Can you go to Nora Film's YouTube channel?", "Nora Film"),
        ("go to MrBeast's channel", "MrBeast"),
        ("Take me to Mr. Beast's channel", "Mr. Beast"),
        ("Open up Linus Tech Tips' channel please", "Linus Tech Tips"),
        ("pull up the channel of Tom Scott", "Tom Scott"),
        ("Go to the YouTube channel called Practical Engineering", "Practical Engineering"),
        ("show me veritasium's youtube page", "veritasium"),
        ("Go to the MrBeast YouTube channel", "MrBeast"),
        ("go to MrBeast channel", "MrBeast"),
        ("Can you find me Mark Rober's channel on YouTube?", "Mark Rober"),
        ("I want to see Marques Brownlee's channel", "Marques Brownlee"),
        ("Go to Mr Who's the Boss's channel", "Mr Who's the Boss"),
        ("go on YouTube and go to Mark Rober's channel", "Mark Rober"),
    ],
)  # fmt: skip
def test_a_channel_by_its_name(said, name):
    assert pages.named_channel(said) == name and reword.read_by_a_rule(said)


@pytest.mark.parametrize(
    "said",
    [
        "go to this guy's channel", "Go to his YouTube channel", "Go to the general channel in Slack", "open the random channel", "go to the announcements channel on Discord",
        "Go to MrBeast's channel and play his latest video", "Play MrBeast's newest video", "Go to Nora's Discord channel", "open my channel", "go to my YouTube channel",
        "Go to the next channel", "switch to the weather channel", "subscribe to MrBeast's channel", "What is MrBeast's channel about?", "go to MrBeast's channel's videos",
        "Go to YouTube", "Go to Nora's website", "open channel settings", "go to the Disney channel", "How many subscribers does MrBeast's channel have?",
    ],
)  # fmt: skip
def test_no_channel_of_that_name(said):
    assert pages.named_channel(said) == ""


FOUND = "https://www.youtube.com/@NoraFilms"
RESULTS = [
    el("AXLink", "Someone Else", 20, 300, 180, 40, url="https://www.youtube.com/@someone"),  # the menu at the side
    el("AXLink", "Fan of Nora Films 12 subscribers", 300, 200, 700, 130, url="https://www.youtube.com/@fannora"),
    el("AXLink", "Nora Films @NoraFilms \u2022 1.2M subscribers", 300, 360, 700, 130, url=FOUND),
]


class Named(Browser):
    """YouTube with a page of channels: what is opened is there after `slow` looks."""

    def __init__(self, task, page="https://www.example.com/", results=RESULTS, slow=2, reads="none", **kw):
        super().__init__(task, page, **kw)
        self.results, self.slow, self.pending = results, slow, []
        self.ring = SimpleNamespace(newest=lambda: self.frame)
        self.feedback = []

        async def stream(*a, **k):
            yield reads

        self.provider = SimpleNamespace(brief=True, name="test", stream=stream)

    async def page_address(self):
        if self.pending:
            self.slow -= 1
            if self.slow <= 0:
                self.url = self.pending.pop()
        return self.url

    async def _controls_now(self, _frame):
        return self.results if "results" in self.url else ROW if self.url == VIDEO else []

    async def go(self):
        for turn in range(1, 9):
            await self._see_page()
            line = await self._their_channel(self.frame, turn)
            if not line or line.startswith("done"):
                return line
            self.ran.append(line)
            cmd = parse_line(line)
            if cmd.verb == "open":
                self.pending, self.slow = [line.split('"')[1]], self.slow or 1
            elif cmd.verb == "click":
                self.url = HOME
            self.timings.append(SimpleNamespace(extra={}))
        raise AssertionError(self.ran)


def test_a_named_channel_is_opened_and_nothing_is_played():
    page = Named("Go to Nora Films' YouTube channel")
    assert asyncio.run(page.go()) == 'done "On the channel of Nora Films"'
    assert page.ran == [f'open "{channel_search("Nora Films")}"', f'open "{FOUND}"']


def test_the_first_result_when_none_has_that_name():
    page = Named("Go to Nora the Painter's YouTube channel")
    asyncio.run(page.go())
    assert page.ran[-1] == 'open "https://www.youtube.com/@fannora"'


def test_the_address_is_read_from_the_picture_when_the_page_has_no_links(monkeypatch):
    until = steps.Steps._until
    monkeypatch.setattr(steps.Steps, "_until", lambda self, look, s: until(self, look, min(s, 1.0)))
    page = Named("Go to Nora Films' YouTube channel", results=[], reads="@NoraFilms")
    assert asyncio.run(page.go()) == 'done "On the channel of Nora Films"' and page.ran[-1] == f'open "{FOUND}"'
    page = Named("Go to Nora Films' YouTube channel", results=[])
    assert asyncio.run(page.go()) == "" and "Do not play a video" in page.feedback[0]


def test_from_a_video_of_theirs_by_the_link_beside_subscribe():
    page = Named("Go to Rick Astley's channel", page=VIDEO)
    assert asyncio.run(page.go()) == 'done "On the channel of Rick Astley"' and [r.split()[0] for r in page.ran] == ["click"]
    page = Named("Go to Nora Films' channel", page=VIDEO)  # the video of someone else
    asyncio.run(page.go())
    assert page.ran[0] == f'open "{channel_search("Nora Films")}"'


@pytest.mark.parametrize(("address", "kept"), [(VIDEO, True), (HOME, True), ("https://www.example.com/", False)])
def test_the_users_own_words_count_when_the_video_is_open(monkeypatch, address, kept):
    said = "Can you go to this guy's YouTube channel?"

    async def named(provider, earlier, text):
        return "Can you go to Nora Film's YouTube channel?"

    monkeypatch.setattr("qwenfall.server.session.stand_alone", named)
    b = SimpleNamespace(provider=SimpleNamespace(brief=True), revising=False)
    s = SimpleNamespace(history=[("play Nora Film's video", "Playing", True)], page_address=lambda: asyncio.sleep(0, address))
    assert (asyncio.run(Session.in_full(s, b, said)) == said) is kept


HINTS = [
    "The transcript is in the description.", "the transcript is in the description", "There is a transcript in the description", "It's in the description",
    "no, the transcript is under the description", "You can find the transcript in the description", "open the description to get the transcript",
    "Click more in the description to see the transcript", "look in the description", "This video has a transcript", "the transcript button is at the bottom of the description",
]  # fmt: skip


@pytest.mark.parametrize("said", HINTS)
def test_where_the_transcript_is(said):
    assert va.points_to_transcript(said)


@pytest.mark.parametrize(
    "said",
    ["Read me the description", "What is in the description?", "copy the transcript from the description into a note", "What is a transcript?", "Summarize this video",
     "Put the transcript in a note", "the link is in the description", "Open the first link in the description", "Send the transcript to Nora", "Where is the transcript?"],
)  # fmt: skip
def test_no_hint(said):
    assert not va.points_to_transcript(said)


def test_the_question_is_gone_through_again():
    s = SimpleNamespace(last_video=(100.0, "Skip to where he laughs"), clock=SimpleNamespace(now=lambda: 130.0))
    assert Session.after_video(s, HINTS[0]) == "Skip to where he laughs"
    assert Session.after_video(s, "What does he say about the battery?") == ""
    s.clock = SimpleNamespace(now=lambda: 130.0 + 3600)
    assert Session.after_video(s, HINTS[0]) == ""
    s.last_video = None
    assert Session.after_video(s, HINTS[0]) == ""
