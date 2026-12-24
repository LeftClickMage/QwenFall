""" "Activate captions" is as quick as "pause the video" (the owner, 22 December): one key, no model."""

import pytest

from qwenfall import instant
from test_video_asks import PLAYER, el

NONE = el("Subtitles/closed captions unavailable", 60, 10, "AXCheckBox", value="1")  # read from YouTube, 22 December


def want(said, app="Safari"):
    found = instant.match(said, platform="macos", app=app)
    return found.text if found and found.kind == "video" else None


@pytest.mark.parametrize(
    "said",
    ["Activate captions.", "turn on captions", "Turn on the captions", "turn captions on", "Captions on", "enable subtitles",
     "Can you activate the closed captions?", "show me the subtitles", "switch on CC", "Turn on captions on this video",
     "put the captions back on", "Activate closed captioning"],
)  # fmt: skip
def test_on(said):
    assert want(said) == "captions_on" and want(said, "Notes") is None


@pytest.mark.parametrize(
    "said", ["Deactivate captions", "turn off captions", "turn the subtitles off", "no captions", "get rid of the captions"]
)
def test_off(said):
    assert want(said) == "captions_off"


@pytest.mark.parametrize("said", ["add captions to my video", "write a caption", "open captions.txt", "translate the subtitles"])
def test_something_else(said):
    assert not (want(said) or "").startswith("captions")


def test_the_key():
    off = [PLAYER[0], dict(PLAYER[1], value="0")]
    assert instant.video_lines("captions_on", off, True) == ["press c"]
    assert instant.video_lines("captions_on", PLAYER, True) == [] == instant.video_lines("captions_off", off, True)
    assert want("Captions") == "captions" and want("toggle subtitles") == "captions"
    assert instant.video_lines("captions", off, True) == ["press c"] == instant.video_lines("captions", PLAYER, True)


def test_a_button_that_says_unavailable_may_have_them():
    """23 December, read in Zen: "unavailable" as its name, captions on the video, and the button pressed in."""
    assert instant.video_lines("captions_off", [PLAYER[0], NONE], True) == ["press c"]
    assert instant.video_lines("captions_on", [PLAYER[0], dict(NONE, value="0")], True) == ["press c"]
    assert instant.captions_on([NONE]) is True and instant.captions_on([]) is None and instant.captions_on([dict(NONE, value="0")]) is False
