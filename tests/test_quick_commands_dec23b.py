"""Quick commands, tried with about 1,500 requests on 23 December: wordings that did something else than was asked, or
that no rule read, and look-alikes that must do nothing. No model and no screen."""

import pytest

from qwenfall import instant
from qwenfall.reword import checked, may_reword
from qwenfall.skips import Skip, skip_request
from qwenfall.volume import asked
from qwenfall.wordings import without_ums


def read(said, app="Safari"):
    """What the session makes of it, in its order: without_ums, skip_request, instant.match."""
    text = without_ums(said)
    if skip := skip_request(text):
        return ("middle",) if skip.middle else ("by" if skip.by else "to", skip.seconds)
    found = instant.match(text, platform="macos", app=app)
    if found is None:
        return None
    if found.kind == "press":
        return ("press", "+".join(found.keys))
    return (found.kind, found.pages or found.dy) if found.kind == "scroll" else (found.kind, found.text)


@pytest.mark.parametrize("app", ["Safari", "Zen"])
@pytest.mark.parametrize(
    ("said", "speed"),
    [
        # went to 1:30 or 0:30 in the video
        ("let's play it at 1.5", 1.5), ("play it at 1.5 for me", 1.5), ("play it at zero point five on YouTube", 0.5), ("play at one point five", 1.5),
        # "one point two five" was heard as "1.2 five", "one and a half" as "one and 0.5x"
        ("play it at one point two five", 1.25), ("one point seven five x", 1.75), ("one and a half speed", 1.5), ("set the speed to one and a quarter", 1.25),
        ("one and three quarters speed", 1.75), ("slow it down to half", 0.5), ("play at 75 percent speed", 0.75), ("bump the speed up to 1.5", 1.5),
        ("make it go 1.5 times faster", 1.5), ("play it two times faster", 2), ("make the speed normal again", 1), ("play it at like double speed", 2),
        ("play it at two times", 2), ("two times speed", 2),
    ],
)  # fmt: skip
def test_speeds(said, speed, app):
    assert read(said, app) == ("video", f"speed {speed:g}")


@pytest.mark.parametrize(
    "said",
    ["play it 2 times", "run this 2 times", "watch it two times", "play the video 2 times", "two times", "go 2 times", "set the line spacing to 1.5", "the answer is one point five", "make the picture 2x", "read it to me at 1.5x speed"],
)  # fmt: skip
def test_no_speed(said):
    assert read(said) is None


@pytest.mark.parametrize(
    ("said", "want"),
    [
        ("go to two thirty", ("to", 150)), ("jump to 2 30", ("to", 150)), ("skip ahead 30", ("by", 30)), ("rewind fifteen", ("by", -15)),
        ("go back a bit", ("by", -10)), ("skip ahead a few seconds", ("by", 10)), ("skip ahead a couple of minutes", ("by", 120)), ("skip like, thirty seconds", ("by", 30)),
        ("go back like, ten seconds", ("by", -10)), ("skip ahead 2 minutes or something", ("by", 120)), ("go back to 5 minutes", ("to", 300)), ("play it at 2", ("to", 120)),
        # no times
        ("go back to 2019", None), ("go back to the 90s", None), ("go back to twenty nineteen", None), ("go to seven eleven", None), ("go back 3", None), ("go back 10 days", None), ("go back 3 pages", None),
        ("skip two questions", None), ("skip to question 5", None), ("go to page 5", None),
    ],
)  # fmt: skip
def test_skips(said, want):
    assert read(said) == want


def test_the_smallest_skip_is_one_key():
    # "Go back 2 seconds" was answered with "That is further than I can skip."
    assert Skip(-2, by=True).lines() == ["press left"] and Skip(1, by=True).lines() == ["press right"]
    assert Skip(0).lines() == ["press 0"]


@pytest.mark.parametrize(
    ("said", "want"),
    [
        # "a little" was lost
        ("turn it up a little for me", "+5"), ("let's turn it down a bit", "-5"), ("a little louder", "+5"), ("make it a bit quieter", "-5"), ("turn the volume up just a little bit", "+5"),
        ("turn it all the way down", "=0"), ("turn it way up", "+25"), ("much louder", "+25"), ("drop the volume to 40", "=40"), ("I want the volume to be 50 percent", "=50"),
        ("set it at 30 percent volume", "=30"), ("set the volume to like thirty", "=30"), ("turn the music down", "-10"), ("turn it up on YouTube", "+10"), ("turn it up in Safari", "+10"),
    ],
)  # fmt: skip
def test_volume(said, want):
    assert read(said) == ("volume", want)


@pytest.mark.parametrize("said", ["turn down the brightness", "turn down the offer", "the price is 50", "half the price", "drop it", "lower the price to 50", "drop the file here"])
def test_not_the_volume(said):
    assert read(said) is None and asked(said) is None


@pytest.mark.parametrize("app", ["Safari", "Zen"])
@pytest.mark.parametrize(
    ("said", "want"),
    [
        # searched YouTube for "out of full screen", "the captions", "refresh"
        ("get out of full screen on YouTube", ("video", "fullscreen_off")), ("show me the captions on YouTube", ("video", "captions_on")), ("hit refresh on YouTube", ("press", "cmd+r")),
        ("skip the ad on YouTube", ("video", "skip_ad")), ("turn off the sound on YouTube", ("video", "mute")), ("scroll down in my browser", ("scroll", instant.PLAIN_PAGES)),
        # and these stay searches and pages
        ("look up theater mode on YouTube", ("open", "https://www.youtube.com/results?search_query=theater+mode")),
        ("show me cat videos on YouTube", ("open", "https://www.youtube.com/results?search_query=cat+videos")),
        ("open a new tab on YouTube", ("open", "https://www.youtube.com")), ("play Faster on YouTube", None),
    ],
)  # fmt: skip
def test_where_it_is_to_happen(said, want, app):
    assert read(said, app) == want


def test_the_page_and_not_the_window():
    # "Go to the top in Safari" moved Safari's window to the top of the screen
    assert read("go to the top in Safari") == ("scroll", -instant.TO_THE_END)
    assert read("go to the bottom of the page in Zen", "Zen") == ("scroll", instant.TO_THE_END)
    assert read("make it full screen in Safari")[0] == "place"


@pytest.mark.parametrize("app", ["Safari", "Zen"])
@pytest.mark.parametrize(
    ("said", "n"), [("go to tab 3", 3), ("switch to the third tab", 3), ("first tab", 1), ("open tab number two", 2), ("go back to the first tab", 1), ("take me to tab eight", 8)]
)
def test_a_tab_by_its_number(said, n, app):
    assert read(said, app) == ("press", f"cmd+{n}")


@pytest.mark.parametrize("said", ["go to tab 9", "close the second tab", "close tab 3", "click the second tab", "go to the third table", "move the first tab to the left side", "what is in the first tab"])
def test_no_tab_by_its_number(said):
    found = read(said)
    assert found is None or found[0] != "press"


def test_a_numbered_tab_only_in_a_browser():
    assert read("go to tab 3", "Notes") is None


@pytest.mark.parametrize(
    ("said", "want"),
    [
        # an app called "Notes. Play it faster" was looked for
        ("open Notes. Play it faster.", None), ("quit Safari. Open Notes.", None), ("search YouTube for cats. Turn on the captions.", None),
        ("open Dr. Mario", ("open", "Dr. Mario")), ("search YouTube for Mr. Beast", ("open", "https://www.youtube.com/results?search_query=Mr.+Beast")),
        ("search YouTube for Samuel L. Jackson", ("open", "https://www.youtube.com/results?search_query=Samuel+L.+Jackson")),
        ("quit smoking", None), ("exit the meeting", None), ("quit playing games", None), ("open the description", None),
        ("close the app", ("quit", "Safari")), ("quit the browser", ("quit", "Safari")), ("close this", None), ("close it", None),
        ("open Notes tomorrow", None), ("open Safari doesn't work", None),
    ],
)  # fmt: skip
def test_names(said, want):
    assert read(said) == want


def test_an_app_of_two_words_is_closed_by_name(monkeypatch):
    monkeypatch.setattr(instant.placing, "installed", lambda: {"photo booth": "/x", "tips": "/y"})
    assert read("close Photo Booth") == ("quit", "Photo Booth")
    assert read("close the tips") is None


@pytest.mark.parametrize(
    ("said", "kept"),
    [
        ("play New York, New York", "play New York, New York"), ("scroll, scroll down", "scroll down"), ("search for the dot com bubble", "search for the dot com bubble"), ("open bbc dot co dot uk", "open bbc.co.uk"),
        ("can you like pause it", "can you pause it"), ("can you like this video", "can you like this video"), ("could you like, this video", "could you like, this video"), ("make it look like half", "make it look like half"),
        ("what is it like at ten thousand feet", "what is it like at ten thousand feet"),
    ],
)  # fmt: skip
def test_words_that_stay_and_go(said, kept):
    assert without_ums(said) == kept


@pytest.mark.parametrize(
    ("said", "want"),
    [
        ("pause the video thank you so much", ("video", "pause")), ("oh, pause it", ("video", "pause")), ("wait, go back", ("press", "cmd+[")), ("oops, undo that", ("press", "cmd+z")),
        ("I'd like captions", ("video", "captions_on")), ("I'd like theater mode", ("video", "theater")), ("pause pause pause", ("video", "pause")), ("wait 5 seconds", None), ("I'd like to like this video", ("video", "like")), ("tell Anna thank you so much", None),
    ],
)  # fmt: skip
def test_around_a_command(said, want):
    assert read(said) == want


@pytest.mark.parametrize(
    ("said", "wrong"),
    [
        ("don't pause the video", "pause the video"), ("don't skip the ad", "skip the ad"), ("please don't go back", "go back"), ("I didn't say pause", "pause the video"), ("don't turn off the captions", "turn off captions"),
        ("mute it if an ad comes on", "mute the video"), ("theater mode doesn't work", "theater mode"), ("stop scrolling", "scroll down"), ("close this", "go back"),
        ("turn up the heat", "volume up"), ("make the font size 12 percent", "volume 12%"), ("increase it by 20 percent", "volume 20%"), ("play it 2 times", "play it at 2x"),
    ],
)  # fmt: skip
def test_the_small_models_wrong_answers(said, wrong):
    assert checked(said, wrong) == ""


def test_the_small_models_right_answers():
    for said, right in [
        ("don't show me those captions", "turn off captions"), ("if you can, quiet the video", "mute the video"), ("gimme the page before this one", "go back"), ("go up to 80 percent sound", "volume 80%"),
        ("I missed that, 15 seconds", "go back 15 seconds"), ("run it at 2 times the speed", "play it at 2x"),
    ]:  # fmt: skip
        assert may_reword(said) and checked(said, right) == right
    assert not may_reword("mute my mic") and not may_reword("turn off notifications") and not may_reword("never mind")


COMMANDS = ["pause the video", "turn it up", "go back", "close this tab", "quit Spotify", "skip the ad", "skip ahead 10 seconds", "play it at 1.5", "double speed", "theater mode", "turn off captions", "go to tab 3", "scroll down", "full screen", "mute it"]


@pytest.mark.parametrize("around", ["don't {}", "tell Sam to {}", "how do I {}", "why did you {}", "remind me to {}", "I didn't say {}", "{} in ten minutes", "{} when the ad comes", "{} and then write a summary", "{} doesn't work"])
def test_commands_inside_other_words(around):
    assert not [said for c in COMMANDS if read(said := around.format(c)) is not None]


APPS = {"photo booth": "/a", "adobe premiere pro 2025": "/b", "premiere pro": "/b", "raycast": "/c"}


@pytest.mark.parametrize(
    ("said", "want"),
    [
        ("quit this page", None), ("quit the quiz", None), ("quit the exam", None), ("quit asking", None), ("quit my homework", None), ("quit the line", None), ("exit the building", None), ("quit running", None),
        ("quit Photo Booth", "Photo Booth"), ("quit Premiere", "Premiere"), ("quit Raycat", "Raycat"), ("quit Homemade Tool", "Homemade Tool"), ("quit the Blorp app", "Blorp"), ("quit VLC", "VLC"),
        ("quit Fade In", "Fade In"), ("quit Spotify", "Spotify"), ("quit Apple TV", "TV"), ("quit QwenFall", "QwenFall"), ("quit Zen", "Zen"),
    ],
)  # fmt: skip
def test_only_an_app_is_quit(monkeypatch, said, want):
    monkeypatch.setattr(instant.placing, "installed", lambda: APPS)
    monkeypatch.setattr(instant, "_running", lambda: ["homemade tool"])  # open, but not in Applications
    assert read(said, "Fade In") == (want and ("quit", want))


def test_the_open_apps_by_their_files(monkeypatch):
    out = "/sbin/launchd\n/Volumes/Tools/Homemade Tool.app/Contents/MacOS/tool\n/Applications/Some.app/Contents/Frameworks/Helper.app/Contents/MacOS/Helper\n"
    monkeypatch.setattr(instant.subprocess, "run", lambda *a, **k: instant.subprocess.CompletedProcess(a, 0, out, ""))
    assert "homemade tool" in instant._running()


def test_the_little_window_is_not_the_one_in_front():
    assert read("close the little window") is None and read("can you close this little window for me") is None
    assert read("close the window") == ("close", "close") and read("close this little tab") == ("press", "cmd+w")


@pytest.mark.parametrize("said", ["exit full screen", "leave full screen", "get out of full screen", "turn off full screen", "take it out of full screen", "stop full screen", "exit fullscreen asap", "no more full screen"])
@pytest.mark.parametrize("app", ["Safari", "Zen"])
def test_leaving_full_screen_never_fills_it(said, app):
    assert read(said, app) == ("video", "fullscreen_off")
    for controls in (None, [{"role": "AXButton", "title": "Full screen (f)"}]):
        assert instant.video_lines("fullscreen_off", controls, True) == instant.video_lines("fullscreen_off", controls, True, in_text=True) == ["press escape"]
    assert instant.video_lines("fullscreen", None, True) == ["press f"]
    assert instant.video_lines("fullscreen_off", None, False) is None
