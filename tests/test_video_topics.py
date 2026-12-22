""" "Can you open YouTube and find me Skeppy's latest Minecraft video and play it?" (19 December, 21:24) was looked up
as the channel "SkeppysMinecraft", then played his newest video of any kind and called it Minecraft."""

import asyncio
from types import SimpleNamespace

import pytest

from qwenfall.brain.videos import (
    asks_for_a_video,
    hunt_for,
    name_and_topic,
    only_plays,
    read_hunt,
    same_title,
    videos_on,
)
from test_failed_runs_dec19 import hunt, rows

ASKED = "Can you open YouTube and find me Skeppy's latest Minecraft video and play it?"

NOTHING = "Finally Mr. Who's the Boss's newest video on the nothing product. On any nothing product."  # as it was heard, and it stays that


@pytest.mark.parametrize(
    "said, name, topic, how",
    [
        (ASKED, "Skeppy", "Minecraft", "new"),
        ("play the latest Minecraft video by Skeppy", "Skeppy", "Minecraft", "new"),
        ("Play Skeppy's latest video about Minecraft", "Skeppy", "Minecraft", "new"),
        ("find Skeppy's most recent video where he plays Minecraft and play it", "Skeppy", "Minecraft", "new"),
        ("find the most recent video of Dream playing Minecraft", "Dream", "Minecraft", "new"),
        ("play the latest video by MrBeast about squid game", "MrBeast", "squid game", "new"),
        ("play Mr Who's the Boss's latest Samsung video", "Mr Who's the Boss", "Samsung", "new"),
        ("Find Linus Tech Tips' newest laptop video", "Linus Tech Tips", "laptop", "new"),
        ("play MKBHD's most popular iPhone video", "MKBHD", "iPhone", "top"),
        ("play the first Minecraft video by PewDiePie", "PewDiePie", "Minecraft", "first"),
        ("look up Skeppy and play his latest Minecraft video", "Skeppy", "Minecraft", "new"),
        ("Play his latest Minecraft video", "", "Minecraft", "new"),
        ("find a MrBeast video about islands from at least a year ago", "MrBeast", "islands", "min"),
        (NOTHING.replace("Finally", "Find me"), "Mr. Who's the Boss", "nothing product", "new"),
        ("Put on that newest Linus Tech Tips video the one about laptops", "Linus Tech Tips", "laptops", "new"),
        # no topic
        ("play Skeppy's latest video on the TV", "Skeppy", "", "new"),
        ("play Mr Who's the Boss's most recent video", "Mr Who's the Boss", "", "new"),
        ("Can you go on YouTube and find me Mr. Who's the Boss first video?", "Mr. Who's the Boss", "", "first"),
        ("play MrBeast's newest video on YouTube", "MrBeast", "", "new"),
        ("Find the latest video on YouTube by MrBeast", "MrBeast", "", "new"),
        ("play Dude Perfect's latest full video", "Dude Perfect", "", "new"),
        ("Find a video from two weeks ago by MrBeast and play it", "MrBeast", "", "is"),
    ],
)
def test_the_creator_and_what_it_is_about(said, name, topic, how):
    found = hunt_for(said)
    assert (found.name, found.topic, found.age.how) == (name, topic, how)


class Model:
    def __init__(self, reply):
        self.reply, self.asked = reply, []

    async def stream(self, messages, *a, **kw):
        self.asked.append(messages[-1].content)
        yield self.reply


@pytest.mark.parametrize(
    "words, reply, name, topic",
    [
        ("Skeppy Minecraft", "Skeppy | Minecraft", "Skeppy", "Minecraft"),
        ("Minecraft Skeppy", "Minecraft Skeppy | Minecraft", "Skeppy", "Minecraft"),
        ("Mr Beast squid game", "Mr Beast | Squid Game", "Mr Beast", "squid game"),
        ("Mr Who's the Boss Samsung", "Mr Who's the Boss Samsung | Samsung", "Mr Who's the Boss", "Samsung"),
        ("Mr. Who's the Boss", "Mr. Who's the Boss | the Boss", "Mr. Who's the Boss", ""),
        ("Dude Perfect", "Dude Perfect | YouTube video", "Dude Perfect", ""),  # nobody said that
        ("Ryan Trahan", "Ryan Trahan | none", "Ryan Trahan", ""),
        ("Ryan Trahan", "", "Ryan Trahan", ""),
    ],
)
def test_the_model_splits_a_name_but_adds_nothing(words, reply, name, topic):
    assert asyncio.run(name_and_topic(Model(reply), words)) == (name, topic)


def test_the_list_says_which_ones_are_about_it():
    model = Model("Meet My Girlfriend | 2h ago | no\nI Trapped 100 | Part 2 | 1d ago | yes\nNo answer | 2d ago")
    listed = asyncio.run(videos_on(model, SimpleNamespace(), True, "Minecraft"))
    assert listed == [
        ("Meet My Girlfriend", "2h ago", False),
        ("I Trapped 100 | Part 2", "1d ago", True),
        ("No answer", "2d ago", False),
    ]
    assert "is it a Minecraft video" in model.asked[0]


def test_a_list_written_without_the_bars():
    """Nine videos were thrown away, and the page taken for an empty one."""
    model = Model("Why the Internet is Dying. 9d ago no\nI tested it a year ago - Part 2 3w ago yes\nno age here yes")
    assert asyncio.run(videos_on(model, SimpleNamespace(), True, "phone")) == [
        ("Why the Internet is Dying.", "9d ago", False), ("I tested it a year ago - Part 2", "3w ago", True)
    ]  # fmt: skip
    assert asyncio.run(videos_on(Model("One 2mo ago\nTwo | 3mo ago"), SimpleNamespace(), True)) == [
        ("One", "2mo ago"),
        ("Two", "3mo ago"),
    ]


def test_titles_read_twice():
    assert same_title("I Trapped 100 CURSED SKINS...", "I Trapped 100 Cursed Skins") and same_title("", "anything")
    assert same_title("The iPhone Duo’s Bizarre Comeback", "The iPhone Duo's Bizarre")
    assert not same_title("Meet My Girlfriend", "I Trapped 100 CURSED SKINS...")
    # The three years older one was taken for it.
    assert not same_title("Nothing Phone (3) - What have you done!?", "Nothing Phone (2) Review - Better than iPhone!?")
    assert same_title("7 Days Stranded in The Arctic", "7 Days Stranded In the")


def test_only_playing():
    assert only_plays(ASKED) and only_plays("look up Skeppy and play his latest Minecraft video")
    assert not only_plays("look up Skeppy and play his latest video and then like it")


SKEPPY = [("Meet My Girlfriend", "2h ago", False), ("CURSED SKINS", "1d ago", True), ("Homeless", "2d ago", True)]


@pytest.fixture
def eyes(monkeypatch):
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
    return names


def test_the_newest_that_looks_like_one_is_played(monkeypatch, eyes):
    result, ran, calls = hunt(monkeypatch, ASKED, ["videos"], [SKEPPY], titles=["CURSED SKINS"])
    assert ran[0] == 'open "https://www.youtube.com/@Skeppy/videos"' and [r.split()[0] for r in ran] == [
        "open",
        "click",
    ]
    assert eyes == ['the thumbnail of the video "CURSED SKINS"'] and not calls
    assert result.summary == "Playing: CURSED SKINS"


def test_another_video_than_the_one_clicked_is_left_again(monkeypatch, eyes):
    result, ran, _ = hunt(monkeypatch, ASKED, ["videos"], [SKEPPY], titles=["Meet My Girlfriend", "Cursed Skins"])
    assert [r.split()[0] for r in ran] == ["open", "click", "press", "click"] and ran[2] == "press cmd+["
    assert result.summary == "Playing: CURSED SKINS"


def test_it_does_not_claim_the_wrong_one(monkeypatch, eyes):
    result, ran, _ = hunt(monkeypatch, ASKED, ["videos"], [SKEPPY], titles=["Meet My Girlfriend"] * 2)
    assert len(ran) == 4 and "This is playing: Meet My Girlfriend. I was looking for CURSED SKINS" in result.summary


NONE = [[(f"Video {i}.{j}", "3d ago", False) for j in range(6)] for i in range(7)]


def test_far_down_the_channel_is_searched_and_the_newest_taken(monkeypatch, eyes):
    """YouTube puts the best match first, not the newest."""
    found = [("Old one", "4y ago", True), ("Roadster", "2mo ago", True), ("Other", "1d ago", False)]
    result, ran, _ = hunt(
        monkeypatch, "play MKBHD's latest Tesla video", ["videos"], [*NONE, found], titles=["Roadster"]
    )
    assert (
        'open "https://www.youtube.com/@MKBHD/search?query=Tesla"' in ran
        and sum(r.startswith("scroll") for r in ran) == 7
    )
    assert result.summary == "Playing: Roadster (the newest about Tesla that I found)"


def test_it_goes_back_up_to_the_newest_result(monkeypatch, eyes):
    """PewDiePie's newest Minecraft video was sixth; the first result, seven years old, was played."""
    first, second = [("Married", "7y ago", True), ("Maybe again", "2y ago", True)], [("Part 3", "6y ago", True)]
    screens = [*NONE, first, second, [("Part 9", "5y ago", True)], first]
    result, ran, _ = hunt(
        monkeypatch, "play PewDiePie's latest Minecraft video", ["videos"], screens, titles=["Maybe again"]
    )
    assert ran[-2].split()[4] == "-1200" and eyes == ['the thumbnail of the video "Maybe again"']
    assert result.summary.startswith("Playing: Maybe again (the newest about Minecraft")


def test_it_says_that_there_is_none(monkeypatch, eyes):
    result, ran, _ = hunt(monkeypatch, "play Skeppy's latest cooking video", ["videos"], NONE)
    assert (
        result.status == "asked"
        and "none about cooking" in result.summary
        and not any(r.startswith("click") for r in ran)
    )


def test_a_name_without_a_topic_is_as_before(monkeypatch, eyes):
    result, ran, _ = hunt(monkeypatch, "Play Skeppy's latest video", ["videos"], [rows("2h ago", "1d ago")])
    assert result.summary == "Playing: Video 2h ago" and len(ran) == 2


@pytest.mark.parametrize(
    "said, reply, name, topic, how",
    [
        ("Skeppy newest video the Minecraft one", "Skeppy | Minecraft | newest", "Skeppy", "Minecraft", "new"),
        (
            NOTHING,
            "channel: Mr. Who's the Boss | topic: the nothing product | which: newest",
            "Mr. Who's the Boss",
            "nothing product",
            "new",
        ),
        ("the last video Ryan Trahan did", "Ryan Trahan | the last video he did | newest", "Ryan Trahan", "", "new"),
        ("Mr. Beast's newest video", "Mr. Beast | newest | newest", "Mr. Beast", "", "new"),
        (
            "What was PewDiePie's first video, the oldest one, pull it up",
            "PewDiePie | oldest | oldest",
            "PewDiePie",
            "",
            "first",
        ),
        ("Skeppy's most watched video please", "Skeppy | most watched video | most viewed", "Skeppy", "", "top"),
        (
            "video from MrBeast, newest one, squid game",
            "MrBeast | Cooking | newest",
            "MrBeast",
            "",
            "new",
        ),  # nobody said cooking
    ],
)
def test_any_wording_is_read_by_the_model(said, reply, name, topic, how):
    found = asyncio.run(read_hunt(Model(reply), said))
    assert asks_for_a_video(said) and (found.name, found.topic, found.age.how, found.plays) == (name, topic, how, True)


def test_the_model_names_nobody_the_user_did_not():
    for reply in (
        "none | volcanoes | any",
        "National Geographic | volcanoes | any",
        "him | none | newest",
        "",
        "I can not do that",
    ):
        assert asyncio.run(read_hunt(Model(reply), "Fire up a video about volcanoes by him")) is None, reply


@pytest.mark.parametrize(
    "said",
    ["Skip to five minutes in the video", "What is this video about?", "Like the latest MrBeast video", "How many views does MrBeast's newest video have?", "Play the next video",
     "Send Anna the latest MrBeast video", "Find the video I recorded on my desktop", "Finally, open Notes", "Did MrBeast post a video?", "Stop the video"],
)  # fmt: skip
def test_not_one_video_to_open(said):
    assert not asks_for_a_video(said)


def test_a_wording_no_rule_knows_does_not_click_around(monkeypatch, eyes):
    """22:04: with a chat window in front, the 4B clicked on the rows of a table in it."""
    import qwenfall.brain.loop as loop

    async def read(provider, task):
        return await read_hunt(Model("Skeppy | Minecraft | newest"), task)

    monkeypatch.setattr(loop, "read_hunt", read)
    result, ran, calls = hunt(
        monkeypatch, "Skeppy newest video the Minecraft one", ["videos"], [SKEPPY], titles=["CURSED SKINS"]
    )
    assert [r.split()[0] for r in ran] == ["open", "click"] and not calls and result.summary == "Playing: CURSED SKINS"


def test_of_the_same_age_the_one_that_names_it(monkeypatch, eyes):
    found = [
        ("CMF Phone 2 Pro", "1y ago", True),
        ("Nothing Phone (2)", "3y ago", True),
        ("Nothing Phone (3)", "1y ago", True),
    ]
    result, _, _ = hunt(
        monkeypatch,
        NOTHING.replace("Finally", "Find me"),
        ["videos"],
        [*NONE, found],
        titles=["Nothing Phone (3)"],
        handle="Mrwhosetheboss",
    )
    assert result.summary == "Found it: Nothing Phone (3) (1y ago)"  # "find": it is shown, not started


def test_what_his_videos_page_turned_down_stays_so(monkeypatch, eyes):
    """ "The BEST Phone of 2026", two weeks old, was played: no on his Videos page, yes in the search."""
    back = [*NONE[:-1], [(f"Old {i}", "2mo ago", False) for i in range(6)]]  # the newest first
    found = [("The BEST Phone of 2026.", "2w ago", True), ("Nothing Phone (3)", "1y ago", True)]
    said = NOTHING.replace("Finally", "Play")
    result, _, _ = hunt(
        monkeypatch, said, ["videos"], [*back, found], titles=["Nothing Phone (3)"], handle="Mrwhosetheboss"
    )
    assert "Nothing Phone (3)" in result.summary and "BEST" not in result.summary
    # ... but one that names it was missed there.
    found = [("Nothing Headphone (2)", "2w ago", True), ("Nothing Phone (3)", "1y ago", True)]
    result, _, _ = hunt(
        monkeypatch, said, ["videos"], [*back, found], titles=["Nothing Headphone (2)"], handle="Mrwhosetheboss"
    )
    assert "Nothing Headphone (2)" in result.summary
