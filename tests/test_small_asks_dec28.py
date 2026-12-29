"""One key in many words (28 December 2026): chapters, the mini player, autoplay, songs, the address bar, history, reader view,
printing, screenshots, the lock. The wordings are from a local model."""

import collections
import json
from pathlib import Path

import pytest

from tantis import extra_keys, instant, media, small_asks

ROWS = [json.loads(line) for line in (Path(__file__).parent / "data" / "keys_wordings_dec28.jsonl").read_text(encoding="utf-8").splitlines()]


def got(said, app="Safari"):
    found = instant.match(said, platform="macos", app=app)
    if found is None:
        return (media.asked(said) or ("",))[0]
    if found.kind == "press":
        return next((name for name in extra_keys._KEYS if extra_keys.keys(name, app, True) == tuple(found.keys)), "press")
    return found.text if found.kind == "video" else found.kind


def test_the_wordings():
    from tantis.wordings import without_ums

    hits, total = collections.Counter(), collections.Counter()
    for row in ROWS:
        total[row["want"]] += 1
        answer = got(without_ums(row["said"]))
        hits[row["want"]] += answer not in small_asks._SAID if row["want"] == "none" else answer == row["want"]
    assert hits["none"] == total["none"] > 250
    kinds = [k for k in total if k != "none"]
    assert sum(hits[k] for k in kinds) >= 0.8 * sum(total[k] for k in kinds)


@pytest.mark.parametrize(
    "said, want",
    [
        ("open internet history", "history"),
        ("could you put this video in the mini player", "miniplayer"),
        ("get rid of the YouTube mini player", "miniplayer_off"),
        ("Turn YouTube's autoplay off", "autoplay_off"),
        ("move the cursor to the address bar", "address_bar"),
        ("snip just this section", "screenshot_area"),
        ("capture my entire screen", "screenshot"),
        ("lock my pc", "lock"),
        ("go back to the previous track", "previous track"),
    ],
)
def test_these_are(said, want):
    assert got(said) == want


@pytest.mark.parametrize(
    "said",
    [
        "how do I take a screenshot", "remind me to lock my computer", "don't lock my computer", "print two copies of my essay", "search my history for that recipe",
        "tell me about the history of Rome", "lock the note", "play the next episode", "send the screenshot to Nora", "clear my browsing history", "go back to the one before this",
        "record the entire screen", "kill Spotify", "skip to chapter 4 of my textbook",
    ],
)  # fmt: skip
def test_these_are_not(said):
    assert got(said) not in small_asks._SAID


def test_a_browser_thing_needs_a_browser():
    assert instant.match("print this out", platform="macos", app="Safari") is not None
    assert instant.match("print this out", platform="macos", app="Notes") is None
    assert instant.match("snip this part", platform="macos", app="Notes").keys == ("cmd", "shift", "4")
    assert media.asked("put on the next song on Spotify") == ("next track", "Spotify")
