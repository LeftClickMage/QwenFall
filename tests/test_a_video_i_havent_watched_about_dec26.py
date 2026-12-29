"""26 December, 21:53: "Find me a video I haven't watched about the Fly Cam Zest Pro stabilizer." did not press "Unwatched".
The wish was cut out together with "a video" before it, "Find me about the ..." is no request for a video, and so the wish
was dropped. "A YouTube video that I haven't watched about ..." had worked four hours before."""

import itertools

import pytest
from test_a_video_by_someone_dec26 import play

from tantis.brain.unwatched import without_the_wish

SAID = "Find me a video I haven't watched about the Fly Cam Zest Pro stabilizer."


@pytest.mark.parametrize("said", [SAID, "Find me a YouTube video that I haven't watched about the Fly Cam Zest Pro stabilizer."])
def test_unwatched_is_pressed_and_then_a_video(monkeypatch, said):
    _, ran, brain, _ = play(monkeypatch, said, creator=False)
    assert ran[0].startswith('open "https://www.youtube.com/results?search_query=') and "Zest" in ran[0] and "watched" not in ran[0]
    clicks = [r for r in ran if r.startswith("click")]
    # The button above the results, then one of them: without the wish there is only the second click.
    assert brain._unwatched and len(clicks) == 2 and int(clicks[0].split()[2]) < 150 < int(clicks[1].split()[2])


@pytest.mark.parametrize("what", ["a video", "a YouTube video", "a new video", "videos", "one video", "some video", "any video"])
@pytest.mark.parametrize("wish", ["I haven't watched", "that I haven't watched yet", "I have not seen", "I haven't seen before", "I've never watched"])
def test_what_is_asked_for_stays(what, wish):
    for lead, topic in itertools.product(["Find", "find", "Find me", "Play", "Can you play me", "Show me", "Search for", "I want"], ["about the Fly Cam Zest Pro", "on black holes", "by Mark Rober"]):
        plain = without_the_wish(f"{lead} {what} {wish} {topic}")
        assert plain.endswith(topic) and "video" in plain and "watched" not in plain and "seen" not in plain, (lead, topic, plain)


@pytest.mark.parametrize(("said", "plain"), [
    ("Find a video about cats, one I haven't watched", "Find a video about cats"),
    ("Play a MrBeast video, something I haven't seen yet", "Play a MrBeast video"),
])  # fmt: skip
def test_a_second_mention_goes(said, plain):
    assert without_the_wish(said) == plain


@pytest.mark.parametrize("said", ["Show me a video that I have not watched yet", "Can you play a video that I have never seen?", "Show me something I haven't seen on YouTube"])
def test_about_nothing_is_read_elsewhere(said):
    assert without_the_wish(said) == ""
