"""Other words for what QwenFall can do (wordings.py, reword.py). The owner, 22 December: "generate a ton of different
wordings for the things it can already do": 'a video on this YouTuber's page that was posted three months ago or later'
had scrolled about for a minute, as only "this channel" was known."""

import asyncio
from pathlib import Path

import pytest

from routes import route, sets
from test_failed_runs_dec19 import hunt, rows

from qwenfall import reword as rw
from qwenfall import wordings
from qwenfall.brain.videos import hunt_for

ASKED = "Find me a video on this YouTuber's page that was posted three months ago or later."
SETS = list(sets(Path(__file__).parent / "data" / "wordings.txt"))
HOME = "https://www.youtube.com/@someone"


@pytest.mark.parametrize(("meant", "said"), SETS, ids=[m.split("|")[0][:40] for m, _ in SETS])
def test_every_wording_means_the_same(meant, said):
    want = [None] if meant == "!" else [route(m) for m in meant.split("|")]
    assert meant == "!" or None not in want
    wrong = {w: r for w in said if (r := route(w)) not in want}
    assert not wrong


def test_the_failed_request():
    found = hunt_for(ASKED)
    assert found.here and not found.name and (found.age.how, round(found.age.days)) == ("max", 91)
    assert found.age.fits("2 months ago") and not found.age.fits("5 months ago")


@pytest.mark.parametrize(
    ("said", "how"),
    [("three months ago or later", "max"), ("three months ago or earlier", "min"), ("since a week ago", "max"),
     ("three months ago or more", "min"), ("from last year", "max"), ("two weeks ago", "is"), ("a year old or newer", "max")],
)  # fmt: skip
def test_later_is_newer(said, how):
    assert hunt_for(f"find a video on this channel {said}").age.how == how


@pytest.mark.parametrize(
    ("page", "ran"),
    [
        (HOME, [f'open "{HOME}/videos"']),  # its own page: to the list of its videos
        (HOME + "/videos", []),  # already there
        ("", []),  # an app that cannot read the address: the page that is open, as before
    ],
)
def test_the_videos_of_the_channel_that_is_open(monkeypatch, page, ran):
    async def address(self):
        return page

    monkeypatch.setattr("qwenfall.brain.steps.Steps._read_page", address)
    screens = [rows("2mo ago", "4mo ago", "5mo ago")]
    result, did, calls = hunt(monkeypatch, ASKED, ["videos"], screens, max_turns=4)
    assert (result.status, result.summary) == ("done", "Found it: Video 2mo ago (2mo ago)") and not calls
    assert did == ran


@pytest.mark.parametrize(
    ("text", "said", "want"),
    [
        ("make those talking words show up", "turn on captions", "turn on captions"),
        ("get Safari going", "open Safari", "open Safari"),
        ("been Safari", "open Safari", "open Safari"),
        ("put the noise at thirty", "volume 30%", "volume 30%"),
        ("shift to five minutes", "skip to 5 minutes", "skip to 5 minutes"),
        ("Boost the pace", "speed up the video (it plays faster)", "speed up the video"),
        ("get Safari going", "open Firefox", ""),  # not the user's word
        ("put the noise at thirty", "volume 80%", ""),
        ("do a little dance", "resume the video", ""),
        ("shift to five minutes", "skip to 9 minutes", ""),
        ("whatever", "quit Safari", ""),  # not on the list
        ("whatever", "none", ""),
        ("whatever", "", ""),
        ("whatever", "press cmd+q", ""),
    ],
)
def test_what_the_model_says_is_checked(text, said, want):
    assert rw.checked(text, said) == want


@pytest.mark.parametrize(
    "said",
    ["Tell Anna I am late", "Delete this", "What is a volume?", "Turn it up and then open Safari", "Send it",
     "Click the blue button", "Buy this one", "Do the next question", 'say "pause"', "word " * 30],
)  # fmt: skip
def test_what_is_never_reworded(said):
    assert not rw.may_reword(said)


def test_nothing_on_the_list_closes_or_sends():
    for command in rw.FIXED:
        found = route(command)
        assert found is not None, command
        assert found[0] != "files" and (found[0] != "instant" or found[1] != "quit" and "w" not in found[3])


def test_a_model_that_fails_changes_nothing():
    class Broken:
        async def stream(self, *a, **kw):
            raise RuntimeError
            yield

    assert asyncio.run(rw.reword(Broken(), "make it pop")) == ""


def test_a_video_by_its_views_is_no_file():
    assert route("Please select the video that has over 500,000 views")[0] == "hunt"


def test_whole_requests_only():
    for said in ("tell Sam to pause the video", "write down go back", "turn on captions in the settings and log out"):
        assert not wordings.quick(said)


def test_an_address_they_give_is_not_opened():
    from qwenfall.reword import checked

    for text in ("use samrivers.example.com for the website", "my website is samrivers.example.com", "put samrivers.example.com under portfolio"):
        assert checked(text, "open samrivers.example.com") == ""
    assert checked("been samrivers.example.com", "open samrivers.example.com") == "open samrivers.example.com"
