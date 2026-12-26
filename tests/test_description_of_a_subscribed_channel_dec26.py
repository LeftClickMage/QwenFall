"""26 December, 17:14, "Skip to the final challenge.": the user has subscribed to the channel, so a bell stands in the place of
Subscribe. The row then began at Like for the app, and the description's "more", 9 pixels too far left of it, was never pressed:
"no transcript". The places are those of that page; the video is made up."""

import asyncio

import pytest

from qwenfall.brain import steps
from test_video_asks import Model, el
from test_video_page_dec25 import Theater

BELL = "Current setting is personalized notifications. Tap to change your notification setting for Nora Films"


class Subscribed(Theater):
    """`row`: what stands left of Like. The side menu is closed, and all of it is still listed."""

    def __init__(self, *a, row=("Join this channel", BELL), more="more", shut=False, **kw):
        super().__init__(*a, **kw)
        self.row, self.more, self.shut = row, more, shut

    def all(self):
        out = [{**el(n, 33, y), "w": 163, "h": 35} for n, y in (("Playlists", 250), ("Your videos", 300), ("Show more", 850))]
        out += [el("Theater mode (t)", 1007, 669), *({**el(n, 175 + 60 * i, 753), "w": 52} for i, n in enumerate(self.row))]
        out += [el("like this video along with 20,256 other people", 851, 755), el("Dislike this video", 930, 755), el("Share", 986, 755)]
        long = 900 if self.open else 0
        out += [{**el("Show less" if self.open else self.more, 433, 862 + long), "w": 35, "h": 18}]
        out += [el("Show transcript", 100, 1500)] if self.open and self.has_transcript else []
        return [*out, el("End", 5, 5000)]

    def act(self, cmd, line):
        super().act(cmd, line)
        if cmd.verb == "click" and self.pressed[-1][0] == self.more and self.pressed[-1][1] == 862:
            self.open = not self.shut


@pytest.mark.parametrize("more", ["more", "...more", "\u2026more"])
@pytest.mark.parametrize("row", [("Join this channel", BELL), (BELL,), ("Subscribe to Nora Films.",), ("Subscribed",), ()])
def test_the_description_opens_with_and_without_a_subscription(row, more):
    page = Subscribed("Skip to the final challenge.", Model("1:04"), row=row, more=more)
    assert asyncio.run(page.go()) == 'done "Skipped to 1:04"', page.ran
    assert [n for n, _ in page.pressed] == [more, "Show transcript"]


def test_the_side_menu_is_left_alone():
    page = Subscribed("Skip to the final challenge.", Model("1:04"), more="Something else")
    asyncio.run(page.go())
    assert "Show more" not in [n for n, _ in page.pressed]


def test_it_says_so_when_the_description_did_not_open():
    page = Subscribed("Skip to the final challenge.", Model("1:04"), shut=True)
    assert asyncio.run(page.go()) == 'done "answered"'
    assert "could not open its description" in page.ran[-2] and "no transcript" not in page.ran[-2]


def test_the_bell_is_a_part_of_the_row():
    assert steps._VIDEO_ROW.fullmatch(BELL) and steps._VIDEO_ROW.fullmatch("Join this channel")
    assert not steps._VIDEO_ROW.fullmatch("Subscriptions") and not steps._VIDEO_ROW.fullmatch("Settings")
