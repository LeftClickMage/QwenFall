"""28 December: "Can you look up a YouTube video by Mr Beast, his newest one, and play it?" opened the videos of the channel that was
on the screen and played its newest: "his newest one" was read as that channel's, and the name before it was dropped."""

import asyncio

import pytest

from tantis.brain.videos import guessed_handle, hunt_for, like_the_name, whose_video
from tantis.wordings import by_name
from test_brain import _live, _screen_moves_after_each_action
from test_failed_runs_dec19 import as_brain_host
from test_old_videos_dec23 import page as videos

SAID = "Can you look up a YouTube video by Mr Beast, his newest one, and play it?"
ON_SCREEN = "https://www.youtube.com/@HICONSUMPTION/videos"


@pytest.mark.parametrize(
    ("said", "name", "which"),
    [
        (SAID, "Mr Beast", "new"),
        ("Can you look up a YouTube video by Mr. Beast, his newest one, and play it?", "Mr. Beast", "new"),
        ("Can you look up a YouTube video by Mr. Beast. His newest one. And play it.", "Mr. Beast", "new"),
        ("Can you look up a YouTube video by Mr Beast? His newest one. Play it.", "Mr Beast", "new"),
        ("lookup a YouTube video by Mr Beast, his newest one, and play it", "Mr Beast", "new"),
        ("play a video by Mr Beast, his newest one", "Mr Beast", "new"),
        ("play a mr beast video, his latest", "mr beast", "new"),
        ("I want to watch a MrBeast video, his newest one", "MrBeast", "new"),
        ("Play a MrBeast video, the newest one", "MrBeast", "new"),
        ("Can you play me something by MrBeast, his newest video?", "MrBeast", "new"),
        ("Look up a video by MrBeast and play his newest one", "MrBeast", "new"),
        ("Look up Mr Beast and play his newest video", "Mr Beast", "new"),
        ("look up mrbeast, his newest video, and play it", "mrbeast", "new"),
        ("Go to MrBeast's channel and play his newest video", "MrBeast", "new"),
        ("Do you know MrBeast? Play his newest video.", "MrBeast", "new"),
        ("I love MrBeast, play his newest video", "MrBeast", "new"),
        ("Look up Emma Chamberlain's videos and play her most recent one", "Emma Chamberlain", "new"),
        ("play a youtube video by the try guys, their latest", "the try guys", "new"),
        ("Find a YouTube video by Veritasium, preferably his newest one, and play it", "Veritasium", "new"),
        ("Play a video by Linus Tech Tips, the most recent one, please", "Linus Tech Tips", "new"),
        ("Play a video by Skeppy, his most popular one", "Skeppy", "top"),
        ("Play a video by Skeppy, his oldest one", "Skeppy", "first"),
        ("Play Dream's videos, his first one", "Dream", "first"),
        ("Can you find the latest video by MrBeast?", "MrBeast", "new"),
        ("Can you lookup Mr Beast's newest video and play it", "Mr Beast", "new"),
    ],
)
def test_whoever_was_named_is_meant(said, name, which):
    hunt = hunt_for(said)
    assert (hunt.name, hunt.age.how, hunt.here) == (name, which, False)


def test_what_it_is_about_is_kept():
    hunt = hunt_for("Find me a video by Marques Brownlee about the iPhone, his newest one")
    assert (hunt.name, hunt.topic, hunt.plays) == ("Marques Brownlee", "iPhone", False)


@pytest.mark.parametrize(
    "said",
    ["play his newest video", "play his newest one", "Hey Tantis, play his newest video", "play his newest video on YouTube", "play the newest video on this channel", "look up his newest video"]
    + [f"Go to {which} {who}'s channel and play his newest video" for which in ("this", "the") for who in ("YouTuber", "Creator", "streamer", "person")]
    + ["play the newest video on this YouTuber's page"],
)
def test_nobody_named_is_the_channel_on_the_screen(said):
    hunt = hunt_for(said)
    assert (hunt.name, hunt.here, hunt.plays) == ("", True, True)


@pytest.mark.parametrize(
    "said",
    [
        "play a video of cats, the newest one",
        "Open a video by him, his newest one",
        "find a video by this guy, his latest one",
        "play a video by the creator, his newest one",
        "play a video from YouTube, the newest one",
        "Look up a video by MrBeast and play the first one",
    ],
)
def test_no_name_is_made_up(said):
    assert by_name(said) == said and hunt_for(said) is None


@pytest.mark.parametrize(
    ("said", "plays"),
    [
        ("look up the newest video by Mr Beast", True),
        ("pull up MrBeast's latest video", True),
        ("look up MrBeast's newest video but don't play it", False),
        ("look up MrBeast's newest videos", False),
        ("find MrBeast's newest video", False),
    ],
)
def test_a_video_that_is_looked_up_is_pulled_up(said, plays):
    assert hunt_for(said).plays == plays


@pytest.mark.parametrize("said", ["look up a YouTube video by Mr Beast", "lookup a YouTube video by Mr Beast", "Can you look a video by Mr Beast up?"])
def test_any_video_of_theirs(said):
    hunt = whose_video(said)
    assert (hunt.name, hunt.someones, hunt.plays) == ("Mr Beast", True, True)


@pytest.mark.parametrize("name", ["Mr Beast", "Mr. Beast", "MrBeast"])
def test_the_name_as_it_is_heard_is_their_channel(name):
    assert guessed_handle(name).lower() == "mrbeast"
    assert like_the_name("MrBeast", name) and not like_the_name("MrBeastGaming", name) and not like_the_name("HICONSUMPTION", name)


def run(monkeypatch, task, kinds=("videos",), handle="MrBeast"):
    """`task` with the videos of another channel in front."""
    as_brain_host(monkeypatch, "macos")
    kinds = list(kinds)

    def says(name, answer):
        async def said(*a):
            return answer()

        monkeypatch.setattr(f"tantis.brain.loop.{name}", said)

    says("is_creator", lambda: False)  # the model does not know the name as it was heard
    says("page_kind", lambda: kinds.pop(0) if len(kinds) > 1 else kinds[0])
    says("first_handle", lambda: handle)
    says("youtube_video", lambda: "yes")
    says("open_title", lambda: "")
    monkeypatch.setattr("tantis.brain.steps.same_picture", lambda *a: False)
    monkeypatch.setattr("tantis.brain.loop.still_empty", lambda *a: set())
    brain, provider, _, _ = _live("", early_done_threshold=None, verify_done=False, platform="macos", coordinate_space="norm1000")
    provider.brief = True

    def address() -> str:
        return next((c.raw[6:-1] for c in reversed(brain._ran) if c.raw.startswith("open ")), ON_SCREEN)

    async def page():
        return address()

    async def controls(frame):
        return [dict(el, x=el["x"] * frame.width // 1568, y=el["y"] * frame.height // 1018) for el in videos("3 days ago", "2 weeks ago", "1 month ago")] if "/@" in address() else []

    brain._read_page, brain._page, brain._controls_now = page, ON_SCREEN, controls
    _screen_moves_after_each_action(brain)
    asyncio.run(brain.run(task))
    return [c.raw for c in brain._ran], brain


@pytest.mark.parametrize("said", [SAID, SAID.replace("Mr Beast", "Mr. Beast"), "look up a YouTube video by Mr Beast", "lookup the newest video by Mr Beast"])
def test_the_owners_request_leaves_the_channel_on_the_screen(monkeypatch, said):
    ran, brain = run(monkeypatch, said, kinds=("channels", "videos") if "new" in said else ("videos",))
    opened = [r for r in ran if r.startswith("open ")]
    assert "Mr" in opened[0] and "Beast" in opened[0] and not any("HICONSUMPTION" in r for r in ran)
    assert opened[-1] == 'open "https://www.youtube.com/@MrBeast/videos"'
    assert ran[-1].startswith("click ") and brain._sought == "Video number 1"


def test_his_newest_without_a_name_stays_there(monkeypatch):
    ran, brain = run(monkeypatch, "play his newest video")
    assert [r.split()[0] for r in ran] == ["click"] and brain._sought == "Video number 1"
