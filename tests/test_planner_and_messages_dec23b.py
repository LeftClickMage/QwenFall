"""23 December 2026, second round: the planner's loop, videos and messages, tried with other wordings than the first."""

import asyncio
import json
from unittest.mock import AsyncMock

import pytest

from qwenfall.audio.utterance import is_stop
from qwenfall.brain.answers import chat_with, is_their_chat
from qwenfall.brain.stream_guard import times_asked
from qwenfall.brain.video_asks import video_ask
from qwenfall.brain.videos import Age, hunt_for
from qwenfall.brain.views import asks_views
from qwenfall.config import Config
from qwenfall.server.session import _SAME_AGAIN, Session
from test_brain import _live
from test_old_videos_dec23 import page, start

EXAM = "Do this for every single question in the exam."


def ran(task, *lines):
    brain, _, _, _ = _live("\n".join(lines) + "\n", max_turns=1)
    return [t.command for t in asyncio.run(brain.run(task)).timings]


# ------------------------------------------------------- a reply that only goes round
@pytest.mark.parametrize(
    "task, times",
    [
        ("solve question 200 with Gemini", 0),
        ("answer all 50 questions", 0),
        ("do questions 1 to 40", 0),
        ("find a TV for $500 made in 1999", 0),
        ("find a lamp for 1,250 dollars", 0),
        ("play the 100 greatest goals", 0),
        ("remind me at 10:45", 0),
        ("write 300 words about bees", 0),
        ("put question 40 in the notes", 0),
        ("press space twenty-five times", 25),
        ("hit return thirteen more times", 13),
        ("add a dozen blank lines", 12),
        ("close these 8 tabs", 8),
        ("close the other 15 browser windows", 15),
        ("delete the last 12", 12),
        ("delete the last forty words", 40),
        ("in chapter 7, go through all 20 flashcards", 20),
        ("paste it 6x", 6),
    ],
)
def test_only_a_number_of_things_or_times_counts(task, times):
    assert times_asked(task) == times


@pytest.mark.parametrize("line", ["key return", "hotkey cmd+w", "press option+delete", "press ctrl + w", 'type "yes\\n"', 'open "Notes"'])
def test_every_way_to_write_a_key_that_acts(line):
    assert len(ran(EXAM, *[line] * 40)) == 3


@pytest.mark.parametrize(
    "lines, most",
    [
        (["press return", "wait 100"], 6),
        (["press return", 'note "next"'], 6),
        (["press down", "press return"], 6),
        (['type "hi"', "press return"], 6),
        (["press tab", "press tab", "press return", "wait 50"], 12),
        (["press tab", "press space"], 20),  # box after box
        (["press down", "press up"], 20),
    ],
)
def test_several_lines_that_go_round_are_cut_off_too(lines, most):
    assert 0 < len(ran(EXAM, *lines * 40)) <= most


def test_clicks_that_differ_only_by_their_place():
    down = [f"click 300 {100 + 9 * i}" for i in range(60)]
    assert len(ran("tick all the boxes", *down)) == 30
    assert len(ran("tick all 45 boxes", *down)) == 45
    named = [f'click 300 {100 + 9 * i} "Row {i}"' for i in range(60)]
    assert len(ran("tick all the boxes", *named)) == 60


def test_different_lines_run_as_before():
    lines = [x for i in range(25) for x in (f'type "item {i}"', "press return")]
    assert ran("make a list of 25 animals", *lines) == lines
    assert len(ran("press the space bar 20 times", *["press space", "wait 10"] * 20)) == 40


def test_one_click_for_ever_is_cut_off_where_repeats_are_asked_for():
    """With "every" in the request the same click may be written again, but not without end."""
    assert len(ran(EXAM, *['click 300 200 "Next"'] * 200)) == 30


# ------------------------------------------------------- who a message is for
@pytest.mark.parametrize(
    "who, seen, theirs",
    [
        ("Dan", "Jordan", False), ("Al", "Alice", False), ("Ann", "Joanna", False), ("Mark", "Mary", False), ("Nora", "Dora", False),
        ("Nora", "Nora 🌸", True), ("Marc", "Mark", True), ("José", "José Lind", True), ("Dan", "Dan's phone", True),
        ("Jordan and Casey", "Jordan, Casey & Sam", False), ("Jordan and Casey", "Jordan Reed & Casey Lind", True),
    ],
)  # fmt: skip
def test_a_name_inside_another_name_is_somebody_else(who, seen, theirs):
    assert is_their_chat(who, seen) is theirs


@pytest.mark.parametrize(
    "task, who",
    [
        ("Send Nora a message saying hi", "Nora"),
        ("um can you shoot Nora a quick text", "Nora"),
        ("text my mom that I'm late", "mom"),
        ("message nora that I'm late", "nora"),
        ("text back Nora", "Nora"),
        ("say hi to Nora in Messages", "Nora"),
        ("Ask Nora if she's coming", "Nora"),
        ("Text Uncle Bob happy birthday", "Uncle Bob"),
        ("Message Dr. Smith that I'm late", "Dr. Smith"),
        ("Text Mary-Jane hi", "Mary-Jane"),
        ("Text José hi", "José"),
        ("Text Nora my email address", "Nora"),
        ("Tell Nora the mail arrived", "Nora"),
        ("Reply to Nora\u2019s message", "Nora"),
        ("Text Nora and Jordan that dinner is at 6", "Nora and Jordan"),
        ("Text Nora and tell her that Jordan is coming", "Nora"),
        ("Text Nora, Jordan and Casey are late", "Nora"),
        # nobody
        ("Tell Mom's friend hi", ""),
        ("Tell ChatGPT to write a poem", ""),
        ("Ask Gemini what this means", ""),
        ("Tell Spotify to pause", ""),
        ("Reply to Nora's email", ""),
        ("Send a message to Nora from Mail", ""),
        ("Message Nora by email", ""),
        ("text everybody that I'm late", ""),
        ("tell me about Nora", ""),
    ],
)
def test_who_it_is_for(task, who):
    assert chat_with(task) == who


# ------------------------------------------------------- videos
@pytest.mark.parametrize(
    "task, name, how",
    [
        ("um play the uh newest video from Marques Brownlee please", "Marques Brownlee", "new"),
        ("play the newest video of MrBeast on Zen", "MrBeast", "new"),
        ("play the oldest video by Mark Rober in Safari", "Mark Rober", "first"),
        ("play the newest video of the channel Tom Scott", "Tom Scott", "new"),
        ("find the first video of the channel called Tom Scott and play it", "Tom Scott", "first"),
        ("play the newest video by Life on the Edge", "Life on the Edge", "new"),
    ],
)
def test_whose_video(task, name, how):
    hunt = hunt_for(task)
    assert (hunt.name, hunt.age.how, hunt.topic, hunt.here) == (name, how, "", False)


def test_the_first_minute_is_no_first_video():
    assert hunt_for("play the first minute of the MrBeast video") is None


def test_the_oldest_of_a_channel_still_has_to_be_old_enough():
    """Far down a list "Oldest" is pressed; the first one there may be younger than what was asked for."""
    assert not Age(365, "first").fits("8 months ago") and Age(365, "first").fits("1 year ago")
    assert Age(0, "first").fits("2 days ago")


@pytest.mark.parametrize("task, views", [("how many views did MrBeast's newest video get", False), ("how much views does this have", True), ("how many views does it have", True)])
def test_the_views_of_the_open_video_only(task, views):
    assert asks_views(task) is views


def test_a_part_of_a_page_is_no_part_of_a_video():
    assert video_ask("go to the part of the page about shipping") is None
    assert video_ask("go to the part about shipping").kind == "moment"


def test_the_oldest_first_and_too_new_ends_the_search(monkeypatch):
    """It scrolled on through 40 screens of newer ones."""
    now = page("5 months ago", "4 months ago", "4 months ago")
    brain, hunt = start(monkeypatch, now)
    hunt.age, hunt.sorted, hunt.ordered = Age(365, "first"), False, True
    assert asyncio.run(brain._next_screen(hunt)).startswith('say "I looked through the videos')
    assert hunt.stage == "over"


def test_two_videos_with_one_title(monkeypatch):
    now = page("11 months ago", "1 year ago", "2 years ago", "3 years ago")
    for c in now:
        if c["role"] == "AXLink" and "number 4" in c["title"]:
            c["title"] = c["title"].replace("number 4", "number 2")
    brain, hunt = start(monkeypatch, now, "Play a MrBeast video that was posted at least one year ago")
    assert asyncio.run(brain._next_screen(hunt)) == f"click {round(780 / 1.568)} {round(322 / 1.018)}"


# ------------------------------------------------------- stop, yes, no and again
def asked(title="Quit Messages"):
    session = Session(Config(stt="fake:x"))
    session.asking, answers = ("k", title), []
    session.pending["k"] = None
    session.resolve = lambda key, value: answers.append(value)
    return session, answers


@pytest.mark.parametrize(
    "said, answer",
    [
        ("Don\u2019t quit.", False),
        ("don't quit it", False),
        ("No, thank you.", False),
        ("Please don't", False),
        ("um, no", False),
        ("okay, no", False),
        ("not yet", False),
        ("No, don't do that", False),
        ("Um, yes", True),
        ("Of course", True),
        ("yes please", True),
        ("Quit Messages!", True),
    ],
)
def test_the_answer_to_a_question(said, answer):
    session, answers = asked()
    assert session.answers_question(said) and answers == [answer]


@pytest.mark.parametrize("said", ["yes no", "quit Mail", "don't quit Mail", "no, open Safari", "yes and open Safari", "notes", "okay notes"])
def test_what_is_no_answer(said):
    session, answers = asked()
    assert not session.answers_question(said) and not answers


@pytest.mark.parametrize(
    "said",
    ["stop", "No, stop!", "um stop", "Can you stop?", "stop the task", "stop what you're doing", "Stop scrolling.", "cancel the task",
     "Hold on", "wait", "wait a second", "Forget it", "That\u2019s enough", "don't do that"],
)  # fmt: skip
def test_said_alone_it_is_a_stop(said):
    assert is_stop(said)


@pytest.mark.parametrize(
    "said",
    ["stop the video", "stop the music", "stop the timer", "pause", "cancel my subscription", "wait for the page to load", "stop sharing my screen",
     "don't scroll down", "forget it and open Safari", "stop and open Notes", "cancel", "no", "yes", "please", "um", ""],
)  # fmt: skip
def test_what_is_no_stop(said):
    assert is_stop(said) == (said == "cancel")


def test_stop_typed_while_a_task_runs():
    async def run():
        session = Session(Config())
        session.emit = AsyncMock()
        session.job = asyncio.create_task(asyncio.sleep(30))
        await asyncio.sleep(0)
        await session.receive(json.dumps(dict(type="input.text.append", data=dict(text="stop"))))
        assert session.job.cancelled() and not session.tasks.list()
        await session.close()

    asyncio.run(run())


def test_again_with_a_please():
    for said in ("again", "Again please", "one more time, please.", "do it again please", "again again"):
        assert _SAME_AGAIN.fullmatch(said), said
    for said in ("play it again", "again from the start", "more videos", "please"):
        assert not _SAME_AGAIN.fullmatch(said), said


def test_a_message_to_somebody_with_a_surname():
    assert chat_with("Send Nora Smith a message saying hi") == "Nora"
    assert chat_with("Send Nora a message saying hi") == "Nora"
    assert chat_with("Write John's Bakery a text") == ""
