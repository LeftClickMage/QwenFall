"""28 December 2026, the owner: "Like in YouTube, it couldn't do thumbs up until I told you to add it." What else
YouTube's player and page do by a key or a button. The names of the buttons are those of a real page, read in Safari."""

import pytest

from tantis import instant


def want(said, app="Zen"):
    found = instant.match(said, platform="macos", app=app)
    return found.text if found and found.kind == "video" else None


@pytest.mark.parametrize(
    ("kind", "said"),
    [("chapter_next", x) for x in ("next chapter", "Skip to the next chapter.", "go to the next chapter", "skip this chapter")]
    + [("chapter_previous", x) for x in ("previous chapter", "go back a chapter", "go to the last chapter of the video")]
    + [("miniplayer", x) for x in ("mini player", "open the mini player", "turn on the mini-player", "put the video in the mini player")]
    + [("miniplayer_off", x) for x in ("close the mini player", "exit mini player")]
    + [("autoplay_off", x) for x in ("turn off autoplay", "turn autoplay off", "disable auto play")]
    + [("autoplay_on", x) for x in ("turn on autoplay", "enable autoplay", "autoplay on")],
)  # fmt: skip
def test_what_is_asked(kind, said):
    assert want(said) == kind and want(said, "Notes") is None


@pytest.mark.parametrize(
    "said",
    ["click on the Subscribe button",  # the model presses it (tests/data/wordings.txt)
     "read the next chapter", "what happens in the next chapter",
     "autoplay", "turn off auto-correct", "the mini player is annoying", "play the next song"],
)  # fmt: skip
def test_what_is_not(said):
    assert want(said) not in ("chapter_next", "chapter_previous", "miniplayer", "miniplayer_off", "autoplay_on", "autoplay_off")


def button(title, role="AXButton", x=10, y=10, **kw):
    return dict(role=role, title=title, x=x, y=y, w=30, h=20, **kw)


PLAYER = [button("Pause (k)"), button("Full screen (f)", x=200)]


def test_the_keys():
    lines = lambda w, c: instant.video_lines(w, c, True)  # noqa: E731
    assert lines("chapter_next", PLAYER) == ["press alt+right"] and lines("chapter_previous", PLAYER) == ["press alt+left"]
    assert lines("miniplayer", PLAYER) == ["press i"]
    assert instant.video_lines("miniplayer", PLAYER, False) is None


def test_autoplay_is_switched_only_when_it_is_the_other_way():
    on = [button("Autoplay is on", x=100, y=40)]
    assert instant.video_lines("autoplay_off", on, True)[-1] == 'click 115 50 "Autoplay"'
    assert instant.video_lines("autoplay_on", on, True) == []
    assert instant.video_lines("autoplay_off", PLAYER, True) is None
