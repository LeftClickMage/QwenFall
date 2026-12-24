"""23 December: with another app in front, "resume the video" went to the 4B, which clicked an "Edit" button there. The
video in the browser is meant."""

import pytest

from qwenfall import instant


@pytest.mark.parametrize("app", ["Notes", "Visual Studio Code", "Terminal", "Messages"])
@pytest.mark.parametrize(("said", "want"), [("pause the video", "pause"), ("resume the video", "resume"), ("turn on the captions", "captions_on"), ("play the video at double speed", "speed 2"),
    ("mute the video", "mute"), ("restart the video", "restart"), ("exit full screen on YouTube", "fullscreen_off")])  # fmt: skip
def test_the_browsers_video(app, said, want):
    found = instant.video_beside(said, "macos", app)
    assert (found.kind, found.text, found.browser) == ("video", want, "?")


@pytest.mark.parametrize("app", ["Safari", "Zen", "Spotify", "QuickTime Player", "zoom.us", "DaVinci Resolve", "Final Cut Pro", "Finder", "Microsoft Teams", None])
def test_an_app_with_its_own_video(app):
    assert instant.video_beside("pause the video", "macos", app) is None


@pytest.mark.parametrize("said", ["pause", "stop", "make a video folder", "move the video to the desktop", "open the video", "write about the video", "full screen", "mute"])
def test_no_word_of_the_browsers_video(said):
    assert instant.video_beside(said, "macos", "Notes") is None


def test_a_player_is_there():
    def button(title, role="AXButton"):
        return {"role": role, "title": title}

    assert all(instant.has_player([button(t)]) for t in ("Pause (k)", "Play", "Play video", "Pause keyboard shortcut k"))
    assert not any(instant.has_player(c) for c in (None, [], [button("Playlists")], [button("Play all")], [button("Play", "AXStaticText")]))
