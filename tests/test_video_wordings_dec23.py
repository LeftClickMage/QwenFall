"""Ordinary ways to ask for something with the video (23 December). tests/data/video_wordings.jsonl was written by
gemma4:26b; these are the ones that need no model."""

import json
from pathlib import Path

import pytest

from qwenfall import instant
from qwenfall.reword import may_reword
from qwenfall.skips import skip_request
from qwenfall.wordings import without_ums

ROWS = [json.loads(x) for x in (Path(__file__).parent / "data/video_wordings.jsonl").read_text().splitlines()]


def read(text):
    said = without_ums(text)
    if found := instant.match(said, platform="macos", app="Safari"):
        return found.text.split()[0] if found.kind == "video" else f"{found.kind}:{found.text}"
    skip = skip_request(said)
    if skip is None:
        return None
    return "middle" if skip.middle else "to" if not skip.by else "ahead" if skip.seconds > 0 else "back"


def test_the_wordings():
    assert len(ROWS) > 500
    assert not [(r, got) for r in ROWS if (got := read(r["text"])) != r["want"]]


@pytest.mark.parametrize(
    "said, speed",
    [
        ("Could you set the playback to, um, point seven-five?", 0.75),
        ("So, like, could you make the video go at one point twenty-five speed?", 1.25),
        ("Can you make this play at 0.5 speed?", 0.5),
        ("slow it down to half speed", 0.5),
        ("three quarter speed", 0.75),
        ("play it twice as fast", 2),
        ("play it at 1.5", 1.5),
        ("go back to 1x", 1),
    ],
)
def test_a_speed_in_words(said, speed):
    assert instant.match(without_ums(said), platform="macos", app="Safari").text == f"speed {speed:g}"
    assert skip_request(without_ums(said)) is None


def test_a_time_is_still_a_time():
    assert skip_request("play it at 2").seconds == 120
    assert skip_request("skip to 1.5").seconds == 90
    assert skip_request(without_ums("Could you skip ahead like ten seconds please?")).seconds == 10


def test_like_that_means_something_stays():
    for said in ("make it look like a table", "find me a jacket like this one", "I would like a coffee", "open the page I like"):
        assert "like" in without_ums(said)


@pytest.mark.parametrize("said", ["Um, would you mind, uh, exiting theater mode?", "would you mind leaving theater mode?", "exit theater mode, please?"])
def test_a_mode_is_no_app_to_quit(said):
    assert read(said) == "theater_off"


@pytest.mark.parametrize("said", ["Show me how to mute the audio.", "Would you happen to know how to get into theater mode?", "Through what command is skip performed?"])
def test_a_question_about_it_is_not_carried_out(said):
    assert not may_reword(without_ums(said))
