"""26 December, 17:58: "Can you play me a Mr. Beast video that I haven't watched yet?" searched those words and played
"Inside the Mind of MrBeast". The owner: "a MrBeast video" is one by them, one about them is asked for with "about"."""

import asyncio

import pytest

from qwenfall.brain.videos import about_a_name, guessed_handle, hunt_for, hunts_someone, made_by, whose_video
from test_brain import _live, _screen_moves_after_each_action
from test_failed_runs_dec19 import as_brain_host

SAID = "Can you play me a Mr. Beast video that I haven't watched yet?"


@pytest.mark.parametrize(
    ("said", "name", "sure", "plays"),
    [
        ("Play me a Mr. Beast video", "Mr. Beast", False, True),
        ("Play a Mr Beast video.", "Mr Beast", False, True),
        ("play me a mrbeast video", "mrbeast", False, True),
        ("open youtube and play a mr beast video", "mr beast", False, True),
        ("I want to watch a Mr. Beast video", "Mr. Beast", False, True),
        ("play me a random Mr. Beast video", "Mr. Beast", False, True),
        ("play another MrBeast video on YouTube", "MrBeast", False, True),
        ("play a good MrBeast video in Zen", "MrBeast", False, True),
        ("find me a Mr. Beast video", "Mr. Beast", False, False),
        ("Can you find a Mrbeast video?", "Mrbeast", False, False),
        ("play a video by Mr. Beast", "Mr. Beast", True, True),
        ("put on a video from MrBeast", "MrBeast", False, True),
        ("play a video from Mr Beast", "Mr Beast", False, True),
        ("play a video from Japan", "Japan", False, True),
        ("find a youtube video by MrBeast", "MrBeast", True, False),
        ("search for a youtube video by Mrbeast", "Mrbeast", True, False),
        ("search youtube for a video by MrBeast", "MrBeast", True, True),
        ("play one of MrBeast's videos", "MrBeast", True, True),
        ("put on one of MrBeast\u2019s videos for me", "MrBeast", True, True),
        ("play a video by the Try Guys", "the Try Guys", True, True),
        ("play a video from markiplier", "markiplier", False, True),
    ],
)  # fmt: skip
def test_a_video_of_someone(said, name, sure, plays):
    hunt = whose_video(said)
    assert (hunt.name, hunt.someones, hunt.plays, hunt.topic, hunt.channel) == (name, sure, plays, "", True)
    assert not about_a_name(said)


@pytest.mark.parametrize(
    ("said", "name", "topic"),
    [
        ("play a MrBeast video about squid game", "MrBeast", "squid game"),
        ("play a video by MrBeast about squid game", "MrBeast", "squid game"),
        ("play MrBeast's Minecraft video", "MrBeast", "Minecraft"),
        ("play a Minecraft video by Dream", "Dream", "Minecraft"),
    ],
)
def test_who_and_what_are_kept_apart(said, name, topic):
    hunt = whose_video(said)
    assert (hunt.name, hunt.topic) == (name, topic)


@pytest.mark.parametrize(
    ("said", "name"),
    [
        ("play a video about MrBeast", "MrBeast"),
        ("play a video about mrbeast", "mrbeast"),
        ("play a video about mr beast", "mr beast"),
        ("play a video on MrBeast", "MrBeast"),
        ("find a youtube video about Mr. Beast", "Mr. Beast"),
        ("Can you play a YouTube video about Taylor Swift?", "Taylor Swift"),
        ("play a video about Rome", "Rome"),  # looks like one: asked
    ],
)
def test_about_a_name(said, name):
    assert about_a_name(said) == name and whose_video(said) is None


@pytest.mark.parametrize(
    "said",
    [
        "play a video about cooking",
        "play a video about Roman history",
        "play a video about the French Revolution",
        "play a video about picture-in-picture mode",
        "play a video about this",
    ],
)
def test_about_a_topic_asks_nothing(said):
    assert not about_a_name(said)


@pytest.mark.parametrize("name", ["markiplier", "mark rober", "black holes"])
def test_small_letters_may_be_a_name(name):
    """The model tells them apart: 14 names and 20 topics, all right, 0.3 s each (26 December)."""
    assert about_a_name(f"play a video about {name}") == name


@pytest.mark.parametrize(
    "said",
    [
        "play a cooking video",
        "play a funny video",
        "find me some sourdough videos",
        "play a youtube video",
        "play a 10 minute video",
        "play today's video",
        "play the video",
        "play the Mr. Beast video",
        "play a video",
        "play a video of a cat",
        "play a video on this page",
        "play a video from this channel",
        "play a video from my downloads",
        "play a video from 2019",
        "play a video I took",
        "play a Mr. Beast video and then like it",
        "don't play a video by MrBeast",
        "search YouTube for MrBeast videos",
        "what is in MrBeast's video?",
        "send Sam a video by MrBeast",
        "like a video by MrBeast",
    ],
)
def test_look_alikes(said):
    assert whose_video(said) is None


def test_those_of_an_age_stay_with_hunt_for():
    for said in ("play the latest Mr. Beast video", "play MrBeast's newest video", "find a Mr Beast video from a year ago"):
        assert whose_video(said) is None and hunt_for(said).name.startswith("Mr")


def test_the_is_no_part_of_the_name():
    """26 December: @MrBeastthe was opened, and "Mr. Beast the" searched."""
    hunt = hunt_for("Open Mr. Beast the most popular video.")
    assert (hunt.name, hunt.age.how, guessed_handle(hunt.name)) == ("Mr. Beast", "top", "MrBeast")


def test_the_results_of_a_search_are_not_it():
    assert hunts_someone("search youtube for one of MrBeast's videos")
    assert not hunts_someone("search youtube for videos by MrBeast")


def test_whose_a_result_is():
    link = dict(title="Squid Game by MrBeast 500M views 4 years ago 25 minutes", x=300, y=200, w=500, h=44)
    assert made_by("Mr. Beast", link, []) and not made_by("Beast", dict(link, title="Who is MrBeast? 9 minutes"), [])
    bare = dict(link, title="Squid Game 25 minutes")
    assert made_by("MrBeast", bare, [dict(value="MrBeast", x=300, y=270)])
    assert not made_by("MrBeast", bare, [dict(value="Someone Else", x=300, y=270)])


def link(title, y):
    return dict(role="AXLink", title=f"{title} 12 minutes, 4 seconds", x=300, y=y, w=500, h=44, enabled=True)


CHIP = dict(role="AXRadioButton", title="Unwatched", value="0", x=448, y=90, w=83, h=29, enabled=True)
RESULTS = [link("Inside the Mind of MrBeast", 250), link("How MrBeast Got Rich", 500)]
THEIRS = [link("I Survived 100 Days", 250), link("World's Largest Maze", 500)]


def play(monkeypatch, task, *, creator=True, kinds=("videos",), results=RESULTS, watched=()):
    """`task` on stand-in pages: a channel's Videos page has their videos, a search has videos about them."""
    as_brain_host(monkeypatch, "macos")
    kinds, asked = list(kinds), []

    def says(name, answer):
        async def said(*a):
            asked.append(name)
            return answer()

        monkeypatch.setattr(f"qwenfall.brain.loop.{name}", said)

    says("is_creator", lambda: creator)
    says("page_kind", lambda: kinds.pop(0) if len(kinds) > 1 else kinds[0])
    says("first_handle", lambda: "")
    says("youtube_video", lambda: "yes")
    says("open_title", lambda: "")

    async def split(_provider, name):
        return name, ""

    monkeypatch.setattr("qwenfall.brain.loop.name_and_topic", split)
    monkeypatch.setattr("qwenfall.brain.steps.same_picture", lambda *a: False)
    monkeypatch.setattr("qwenfall.brain.loop.still_empty", lambda *a: set())
    monkeypatch.setattr("qwenfall.brain.loop.told_apart", lambda _f, links: {i: t in watched for i, (t, _) in enumerate(links)})
    brain, provider, _, _ = _live("", early_done_threshold=None, verify_done=False, platform="macos", coordinate_space="norm1000")
    provider.brief = True

    def opened() -> str:
        return next((c.raw for c in reversed(brain._ran) if c.raw.startswith("open ")), "")

    async def controls(frame):
        page = THEIRS if "/@" in opened() else [CHIP, *results]
        return [dict(el, x=el["x"] * frame.width // 1568, y=el["y"] * frame.height // 1018) for el in page]

    brain._controls_now = controls
    _screen_moves_after_each_action(brain)
    result = asyncio.run(brain.run(task))
    return result, [c.raw for c in brain._ran], brain, asked


def test_the_owners_request(monkeypatch):
    _, ran, brain, _ = play(monkeypatch, SAID)
    assert ran[0] == 'open "https://www.youtube.com/@MrBeast/videos"'
    assert [r.split()[0] for r in ran] == ["open", "click"] and brain._sought == "I Survived 100 Days"
    assert not any("results?" in r for r in ran)


def test_one_that_was_watched_is_passed_over_on_their_page(monkeypatch):
    _, ran, brain, _ = play(monkeypatch, SAID, watched={"I Survived 100 Days"})
    assert ran[0].endswith('/@MrBeast/videos"') and brain._sought == "World's Largest Maze"


def test_a_video_by_them_needs_no_question(monkeypatch):
    _, ran, _, asked = play(monkeypatch, "play a video by Mr. Beast")
    assert ran[0].endswith('/@MrBeast/videos"') and "is_creator" not in asked


def test_a_topic_is_still_searched(monkeypatch):
    _, ran, _, _ = play(monkeypatch, "play a Minecraft video", creator=False)
    assert ran[0] == 'open "https://www.youtube.com/results?search_query=Minecraft+video"'


@pytest.mark.parametrize("said", ["play a video about MrBeast", "play a video about mrbeast"])
def test_about_them_keeps_the_word_and_takes_the_first_of_anyone(monkeypatch, said):
    results = [link("How MrBeast Got Rich by Someone Else 2M views 1 year ago", 250), link("I Built a City by MrBeast 90M views 1 year ago", 500)]
    _, ran, brain, _ = play(monkeypatch, said, results=results)
    assert ran[0].lower() == 'open "https://www.youtube.com/results?search_query=about+mrbeast"'
    assert brain._sought.startswith("How MrBeast")  # theirs is not moved up


@pytest.mark.parametrize(
    ("said", "words", "asks"),
    [
        ("play a video about cooking", "cooking+video", False),
        ("play a video about black holes", "black+holes", True),
        ("play a video about Rome", "Rome+video", True),
        ("play a video from Japan", "Japan+video", True),
    ],
)  # fmt: skip
def test_a_topic_is_searched_in_the_words_it_always_was(monkeypatch, said, words, asks):
    _, ran, _, asked = play(monkeypatch, said, creator=False)
    assert ran[0] == f'open "https://www.youtube.com/results?search_query={words}"' and ("is_creator" in asked) == asks


def test_from_them_is_their_channel(monkeypatch):
    _, ran, _, asked = play(monkeypatch, "play a video from Mr Beast")
    assert ran[0].endswith('/@MrBeast/videos"') and "is_creator" in asked


@pytest.mark.parametrize("said", ["play a video from last week", "play a video from 2019", "play a video from this channel", "play a video from yesterday"])
def test_from_a_time_or_a_page_is_nobody(said):
    assert whose_video(said) is None and not about_a_name(said)


def test_their_channel_is_searched_for_the_topic(monkeypatch):
    _, ran, _, _ = play(monkeypatch, "play a MrBeast video about squid game")
    assert ran[0] == 'open "https://www.youtube.com/@MrBeast/search?query=squid+game"' and ran[1].startswith("click ")


def test_without_their_channel_one_that_they_made_is_taken(monkeypatch):
    results = [link("Who is MrBeast?", 250), link("I Built a City by MrBeast 90M views 1 year ago", 500)]
    _, ran, brain, _ = play(monkeypatch, SAID, kinds=("missing", "missing", "channels", "videos"), results=results)
    assert ran[0].endswith('/@MrBeast/videos"') and "sp=EgIQAg" in ran[1]
    assert ran[2] == 'open "https://www.youtube.com/results?search_query=Mr.+Beast"'
    assert brain._sought.startswith("I Built a City")


def test_all_of_theirs_watched_says_so(monkeypatch):
    result, ran, _, _ = play(monkeypatch, SAID, watched={"I Survived 100 Days", "World's Largest Maze"})
    assert ran[0].endswith('/@MrBeast/videos"') and "no video of Mr. Beast" in result.summary


def test_show_me_their_videos_ends_on_their_page(monkeypatch):
    result, ran, _, _ = play(monkeypatch, "show me MrBeast's videos")
    assert ran == ['open "https://www.youtube.com/@MrBeast/videos"'] and result.summary == "These are the videos of MrBeast"


def test_find_shows_it_and_does_not_start_it(monkeypatch):
    async def listed(*a):
        return [("I Survived 100 Days", "3d ago")]

    monkeypatch.setattr("qwenfall.brain.loop.videos_on", listed)
    result, ran, _, _ = play(monkeypatch, "find a video by MrBeast")
    assert ran == ['open "https://www.youtube.com/@MrBeast/videos"'] and result.summary.startswith("Found it: I Survived 100 Days")
