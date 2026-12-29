"""Faults that a review of the later work of 28 December found."""

import pytest

from tantis import instant, media, small_asks


@pytest.mark.parametrize("said", ["get a piece", "take a section", "create a section", "make a part", "give me a section", "do a bit", "make this part", "take the area", "get the section", "make a selection"])
def test_a_part_of_something_is_no_screenshot(said):
    assert small_asks.kind(said) == ""


@pytest.mark.parametrize("said", ["snip this part", "grab this piece", "take a part of the screen", "take only this portion", "screenshot a section"])
def test_a_part_of_the_screen_still_is(said):
    assert small_asks.kind(said) == "screenshot_area"


@pytest.mark.parametrize("said", ["keep the song", "keep the track", "keep the music"])
def test_keeping_a_song_does_not_play_it(said):
    assert media.asked(said) is None


def test_keep_the_music_going_plays():
    assert media.asked("keep the music going") == ("play", "")


@pytest.mark.parametrize("said", ["stop spotify", "pause apple music", "turn off spotify music"])
def test_a_named_player_is_not_the_video_in_the_browser(said):
    assert instant.match(said, platform="macos", app="Safari") is None
    assert media.asked(said)[0] == "pause"


def test_the_small_model_still_gets_the_pages_when_there_are_no_better_ones():
    from test_hidden_lookup_dec28 import Says, run

    page = "<html><head><title>Blur a face</title></head><body>" + "".join(f"<p>To blur a face in the editor, open the Color page and add a Circle window over the face, take {i}.</p>" for i in range(6)) + "</body></html>"
    result = '<html><body><a href="https://guides.example.org/blur"><h3><div>How to blur a face in the editor</div></h3></a><div>A guide.</div></body></html>'

    async def fetch(url):
        return page, url, "ok"

    async def source(url):
        return result, url

    large = Says("1. Choose Effects > Face Refinement > Gaussian.\n2. Press Ctrl+Alt+9.")  # nothing of this is on the page
    small = Says("1. Open the Color page.\n2. Add a Circle window over the face.")

    async def writer():
        return large

    got = run("how do I blur a face in the editor", source, small, writer=writer, fetch=fetch, steps=True)
    assert len(got.steps) == 2 and len(large.asked) == 1 and got.sources[0][1] == "https://guides.example.org/blur"


def test_a_greater_than_key_is_no_hole():
    from tantis.brain import lookup

    said = "To speed up, press > on the keyboard. Click the > arrow beside the network."
    assert lookup.whole(said) == said
    assert lookup.whole("Apply scale with > Scale. Then switch to Edit Mode.") == "Then switch to Edit Mode."


@pytest.mark.parametrize(
    "step, name",
    [("Edit > Select All.", "Edit > Select All"), ("File > Open Recent", "File > Open Recent"), ("Choose Select > Select All.", "Select > Select All"),
     ("Press E or select Solid > Create > Extrude.", "Solid > Create > Extrude"), ("In the menu bar, choose File > Export.", "File > Export")],
)  # fmt: skip
def test_a_verb_inside_a_menu_path_is_part_of_the_name(step, name):
    from tantis.brain import point_session

    assert point_session.step_target(step) == name


def test_scrolling_of_the_mouse_is_not_on_the_trackpad_page():
    from tantis.brain.point_session import known_how

    assert known_how("System Settings", "how do I change the mouse scroll direction")[0][0] == "Mouse"
    assert known_how("System Settings", "turn off natural scrolling")[0][0] == "Trackpad"


def test_a_date_that_cannot_be_read_back_is_not_sent():
    import asyncio
    from types import SimpleNamespace

    from tantis import details
    from tantis.brain import apply

    send = {"role": "AXButton", "title": "Submit Application", "x": 100, "y": 900}

    class Last(apply.Application):
        def __init__(self):
            self.known, self.unread, self.open = {details.SENDS: "yes"}, {"month": "Graduation date"}, {}
            self.began, self.unsigned, self.left = 2, False, SimpleNamespace(signed="", blank={})

        async def read(self):
            return None

        def button(self, page, *patterns):
            return send if apply._SENDS in patterns else None

    with pytest.raises(apply.Ended) as ended:
        asyncio.run(Last().onwards())
    assert "Graduation date" in ended.value.said and "yours" in ended.value.said
