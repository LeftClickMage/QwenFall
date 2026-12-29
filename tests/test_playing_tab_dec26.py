"""26 December: "Open the tab that has a playing video." was searched for on YouTube, and another video opened."""

import json
import subprocess
import sys
import types

import pytest

from tantis import placing, playing
from tantis.playing import Now, Playing, asked, fits

ASKS = """Open the tab that has a playing video.
Open the window that has a playing w video.
Show me the playing video right now.
show me the tab that's playing
go to the tab with the video playing
which tab is playing
which tab is playing music
which tab is playing sound
which tab is playing audio
switch to the video that is playing
take me to whatever is playing
bring up the tab making noise
Show me the tab that has a playing video
open the tab that is playing a video
open the tab where a video is playing
open the tab where the video is playing
open the tab with a playing video
open the tab with the playing video
open the tab playing the video
open the tab that's playing a video right now
open the window that's playing a video
open the window with the video playing
open the window where the video is playing
open the window that is playing
open the playing tab
open the playing video
open the video that's playing
open the video that is currently playing
open the currently playing video
open the currently playing tab
open up the tab that has the video playing
open whatever tab is playing
open whichever tab is playing
open the page that is playing a video
go to the playing tab
go to the playing video
go to the video that's playing
go to the video playing right now
go to the tab that is playing music
go to the tab that is making noise
go to the tab that's making all the noise
go to the tab with sound
go to the tab with audio
go to the tab the sound is coming from
go to the tab where the music is coming from
go to whatever is playing
go back to the tab that is playing
go back to the video that's playing
go back to the playing video
switch to the tab that is playing
switch to the playing tab
switch to the tab with the playing video
switch to the tab making sound
switch over to the tab that's playing
switch to the window that is playing the video
switch to whatever tab is playing the video
jump to the tab that's playing
jump to the playing video
hop to the tab that's playing
head to the tab with the playing video
take me to the tab that's playing
take me to the playing video
take me to the video that is playing right now
take me to the tab that is making that noise
take me back to the tab that is playing
bring me to the tab that's playing
bring up the playing video
bring up the video that is playing
bring up the tab that is playing the music
bring the playing video to the front
bring the tab that is playing to the front
bring the window with the playing video to the front
bring the window that is playing forward
pull up the tab that's playing
pull up the playing video
pull up the video that's currently playing
find the tab that is playing
find the tab that is making noise
find the playing video
find the tab with the video playing
find what tab is playing
find the tab playing audio
locate the tab that is playing
show the playing tab
show the playing video
show the tab with the playing video
show me the playing tab
show me the window that is playing
show me the video that is playing
show me the video that's playing right now
show me which tab is playing
show me where the video is playing
show me where the music is playing
show me what tab the video is playing in
show me what is playing
show me the tab with the music playing
show me the song that is playing
show me the tab I'm watching the video in
show me the YouTube tab that is playing
show me the YouTube video that is playing
open the YouTube tab that's playing
which window is playing the video
which tab is making noise
which tab is making that sound
what tab is playing
what tab is the video playing in
what tab is making noise
where is the video playing
where's the playing video
where is the tab that's playing
where is the music coming from
where is that sound coming from
can you open the tab that has a playing video
can you show me the tab that is playing
could you switch to the tab that's playing please
could you please bring up the playing video
would you take me to the tab with the video playing
please open the tab that is playing
please go to the playing tab
I want to see the tab that is playing
I want to go to the video that's playing
I need to see the playing video
let me see the tab that's playing
let's go to the tab that is playing
hey open the tab that's playing
okay show me the playing video
um open the tab that has a playing video
uh can you go to the tab that's playing
yo can you just pull up the tab that's playing real quick
so like show me the playing video for me
now open the tab that is playing
open the tab that has a playing video please
open the tab that has a video playing in the background
go to the tab with the video I'm watching
open the tab that is still playing
select the tab that is playing
focus the tab that is playing""".splitlines()

NAMED = {
    "Open the tab that has a playing video in Zen.": "Zen",
    "Show me the playing video in Safari": "Safari",
    "go to the tab that's playing in Zen": "Zen",
    "which tab is playing in Safari": "Safari",
    "open the Zen tab that is playing": "Zen",
    "switch to the playing tab in Google Chrome": "Google Chrome",
    "bring up the playing video in my Zen browser": "Zen",
}

OTHERS = """play the video
play this video
play the video in the other tab
play the playing video
keep playing the video
start playing the video
open a video about tabs
open a video
open a video playing guitar
open a playing video
open the video
open the first video
open the video below
open the newest video by Nora Films
open the video about playing chess
open the tab
open the next tab
open a new tab
open a new tab and play a video
open a new window with a playing video
open the tab with Wikipedia
open my YouTube tab
open the YouTube tab in Zen
open the tab with my email
open the tab with sound settings
open sound settings
open Music
open Music and play something
open the playlist
open the playing cards website
open the window behind this one
pause the playing video
pause the tab that is playing
pause the video
stop the video that is playing
stop the tab that's making noise
close the tab that is playing
close the playing tab
close the window that has a playing video
mute the tab that is playing
mute the tab making noise
is the video playing
is a video playing
is anything playing
does the video have sound
the video is not playing
the video isn't playing
the video is playing
why is the video not playing
why is that tab playing
how do I see which tab is playing
when is the movie playing
what's playing
what is playing in theaters
what song is playing
who is playing in this video
what is he playing in the video
tell me what is playing
put the playing video in picture in picture
put the playing video on the left side
make the playing video full screen
move the tab that is playing to the left
move the playing video to a new window
turn up the sound
turn off the sound
search for playing video
search for a video of a dog playing
search YouTube for people playing chess
find a video of someone playing piano
find a video playing guitar
find a game for playing with friends
show me a video of cats playing
show me videos of kids playing
show me the comments of the playing video
show me the playing video's channel
skip the ad
skip to where the music is playing
skip to where he is playing the piano
skip to the part with music
summarize the playing video
summarize the video that is playing
what is the playing video about
like the video that is playing
download the video that is playing
copy the link of the playing video
send the playing video to Nora
open the tab that is not playing
open every tab that is playing
don't open the tab that is playing
open the tab playing in Zen and Safari
go to the video I was watching
write a note about the playing video""".splitlines()


def test_there_are_enough_of_both():
    assert len(set(ASKS)) >= 100 and len(set(OTHERS)) >= 60


@pytest.mark.parametrize("said", ASKS)
def test_it_is_asked_for(said):
    assert asked(said) == Playing("")


@pytest.mark.parametrize(("said", "browser"), NAMED.items())
def test_in_the_browser_that_is_named(said, browser):
    assert asked(said) == Playing(browser)


@pytest.mark.parametrize("said", OTHERS)
def test_something_else_is_asked_for(said):
    assert asked(said) is None


# ---------------------------------------------------------------- what plays
def answers(monkeypatch, out, code=0):
    def run(args, **kw):
        assert args[0] == "/usr/bin/osascript" and kw["timeout"] == playing.ASK_S
        if isinstance(out, Exception):
            raise out
        return types.SimpleNamespace(stdout=out, returncode=code)

    monkeypatch.setattr(playing.subprocess, "run", run)


def test_what_macos_says(monkeypatch):
    answers(monkeypatch, json.dumps({"bundle": "app.zen", "app": "Zen", "title": "Frogs  of the\nAmazon", "artist": "Nora Films", "playing": True}))
    assert playing.now() == Now("Zen", "app.zen", "Frogs of the Amazon", "Nora Films", True)


@pytest.mark.parametrize("out", ["null", "", "no JSON", '{"bundle": ""}', '{"title": "x"}', OSError("gone"), subprocess.TimeoutExpired("osascript", 2)])
def test_nothing_known(monkeypatch, out):
    answers(monkeypatch, out)
    assert playing.now() is None


# ---------------------------------------------------------------- its tab
FROGS = Now("Zen", "app.zen", "Frogs of the Amazon | Part 1", "Nora Films", True)


@pytest.mark.parametrize(("name", "score"), [
    ("Frogs of the Amazon | Part 1", 3), ("Frogs of the Amazon | Part 1 - YouTube", 3), ("(3) Frogs of the Amazon | Part 1 - YouTube", 3),
    ("(12+) Frogs of the Amazon | Part 1 - YouTube \u2014 Zen Browser", 3), ("\u25b6 Frogs of the Amazon | Part 1", 3), ("frogs of the amazon | part 1 - YouTube", 3),
    ("Frogs of the Amazon | Pa\u2026", 2), ("Frogs of the Amaz...", 2), ("Frogs of the Amazon | Part 1 \u2022 Nora Films | A music site", 2),
    ("Frogs of the Amazon | Part 1 | Extended", 1), ("Frogs of the Amazon | Part 10 - YouTube", 0), ("Frogs of the Amazon - YouTube", 0), ("Frogs\u2026", 0),
    ("Watch Frogs of the Amazon | Part 1", 0), ("YouTube", 0), ("", 0), (None, 0),
])  # fmt: skip
def test_the_title_in_the_name_of_a_tab(name, score):
    assert fits(name, FROGS) == score


class Screen:
    """Windows with tabs, front first. Nothing here is on a real screen."""

    def __init__(self, monkeypatch, windows, app="Zen", compact=False, stuck=False, focus=True):
        self.keys, self.raised, self.pressed, self.compact, self.stuck, self.fronted = 0, [], [], compact, stuck, 0
        self.el = {"AXFrontmost": True}
        self.windows = [{"AXTitle": names[0], "AXSubrole": "AXStandardWindow", "tabs": [{"AXTitle": n, "AXSelected": i == 0} for i, n in enumerate(names)]} for names in windows]
        self.el |= {"AXWindows": self.windows, "AXFocusedWindow": self.windows[0] if self.windows else None}

        def act(el, what):
            if what == "AXRaise":
                self.raised.append(self.windows.index(el))
                if focus:
                    self.el["AXFocusedWindow"] = el
            elif not self.stuck:
                self.pressed.append(el["AXTitle"])
                for t in next(w for w in self.windows if any(t is el for t in w["tabs"]))["tabs"]:
                    t["AXSelected"] = t is el

        def tabs(window, _gecko):
            return [] if self.compact and not (self.keys % 2 and window is self.el["AXFocusedWindow"]) else window["tabs"]

        def key():
            self.keys += 1

        def front(*_a):
            self.fronted += 1

        monkeypatch.setitem(sys.modules, "ApplicationServices", types.SimpleNamespace(
            AXIsProcessTrusted=lambda: True, AXUIElementCreateApplication=lambda p: self.el, AXUIElementSetMessagingTimeout=lambda *a: 0,
            AXUIElementPerformAction=act, AXUIElementSetAttributeValue=lambda el, k, v: el.__setitem__(k, v)))  # fmt: skip
        running = types.SimpleNamespace(processIdentifier=lambda: 1, localizedName=lambda: app)
        for n, f in dict(_running=lambda now: running, _get=lambda el, k: el.get(k), _little=lambda w: False, _by_id=lambda w, n: w.get(n),
                         _sidebar_key=key, _tabs=tabs, _to_front=front, _wait=lambda f, s: f()).items():  # fmt: skip
            monkeypatch.setattr(playing, n, f)
        monkeypatch.setattr(playing.time, "sleep", lambda s: None)


TAB = "Frogs of the Amazon | Part 1 - YouTube"


@pytest.mark.parametrize("app", ["Zen", "Safari"])
@pytest.mark.parametrize("compact", [False, True])
def test_a_window_whose_tab_in_front_plays(monkeypatch, app, compact):
    s = Screen(monkeypatch, [["Inbox"], ["News"], ["(3) " + TAB, "Notes"]], app, compact)
    assert playing.show(FROGS) == "Opened the tab \u201cFrogs of the Amazon | Part 1\u201d"
    assert s.raised == [2] and not s.pressed and s.keys == 0


@pytest.mark.parametrize("app", ["Zen", "Safari"])
def test_a_tab_behind_another_one(monkeypatch, app):
    s = Screen(monkeypatch, [["Inbox", "Frogs of the Amazon | Part 2 - YouTube"], ["News", TAB]], app)
    assert "Part 1" in playing.show(FROGS) and s.raised == [1] and s.pressed == [TAB] and s.keys == 0


def test_in_compact_mode_each_window_is_looked_into(monkeypatch):
    s = Screen(monkeypatch, [["Inbox", "Notes"], ["News", TAB], ["Maps"]], compact=True)
    assert "Part 1" in playing.show(FROGS) and s.raised == [0, 1] and s.pressed == [TAB]
    assert s.keys == 4  # each sidebar that came went again


def test_no_match_presses_nothing_and_the_front_window_is_back(monkeypatch):
    s = Screen(monkeypatch, [["Inbox"], ["Frogs of the Amazon - YouTube", "Frogs - YouTube"]], compact=True)
    with pytest.raises(placing.PlacingError, match="cannot tell in which tab"):
        playing.show(FROGS)
    assert s.raised == [0, 1, 0] and not s.pressed and s.keys % 2 == 0


def test_no_key_goes_to_another_window(monkeypatch):
    s = Screen(monkeypatch, [["Inbox"], ["News", TAB]], compact=True, focus=False)
    with pytest.raises(placing.PlacingError):
        playing.show(FROGS)
    assert not s.pressed and s.keys == 2  # only for the one that was in front


def test_two_that_only_begin_like_it(monkeypatch):
    s = Screen(monkeypatch, [["Inbox", "Frogs of the Amazon | Part 1 | Long", "Frogs of the Amazon | Part 1 | Short"]], "Safari")
    with pytest.raises(placing.PlacingError, match="cannot tell"):
        playing.show(FROGS)
    assert not s.pressed


def test_a_press_without_effect_is_no_success(monkeypatch):
    Screen(monkeypatch, [["Inbox", TAB]], stuck=True)
    with pytest.raises(placing.PlacingError, match="did not switch"):
        playing.show(FROGS)


def test_paused_is_still_shown(monkeypatch):
    s = Screen(monkeypatch, [["Inbox", TAB]])
    assert "Part 1" in playing.show(Now("Zen", "app.zen", FROGS.title, "", False)) and s.pressed == [TAB]


def test_a_window_in_the_dock_comes_back(monkeypatch):
    s = Screen(monkeypatch, [["Inbox"], [TAB]])
    s.windows[1]["AXMinimized"] = True
    playing.show(FROGS)
    assert s.windows[1]["AXMinimized"] is False and s.raised == [1]


def test_nothing_plays(monkeypatch):
    s = Screen(monkeypatch, [["Inbox"]])
    with pytest.raises(placing.PlacingError, match="Nothing is playing right now"):
        playing.show(None)
    assert not s.raised and not s.fronted


def test_another_browser_than_the_one_that_plays(monkeypatch):
    s = Screen(monkeypatch, [[TAB]])
    with pytest.raises(placing.PlacingError, match="Nothing is playing in Safari. It is Zen that plays"):
        playing.show(FROGS, "Safari")
    assert not s.raised
    assert "Part 1" in playing.show(FROGS, "Zen")


def test_an_app_that_is_no_browser_comes_to_the_front(monkeypatch):
    s = Screen(monkeypatch, [["Music"]], "Music")
    assert playing.show(Now("Music", "com.apple.Music", "A song", "", True)) == "Opened Music" and s.fronted == 1 and not s.raised


def test_the_answer_of_its_own_process(monkeypatch):
    for out, ok in ((json.dumps({"ok": True, "say": "Opened"}), True), (json.dumps({"ok": False, "say": "Nothing is playing right now."}), False), ("", False)):
        monkeypatch.setattr(playing.subprocess, "run", lambda *a, _out=out, **k: types.SimpleNamespace(stdout=_out))
        if ok:
            assert playing.change() == "Opened"
        else:
            with pytest.raises(placing.PlacingError):
                playing.change("Zen")


@pytest.mark.parametrize("said", ["Get the video playing again.", "Get the video playing!", "keep the music playing"])
def test_to_start_it_is_something_else(said):
    assert playing.asked(said) is None


@pytest.mark.parametrize("said", ["Show me the playing video right now.", "Open the window that has a playing w video.", "Open the tab that has a playing video."])
def test_in_a_session_no_model_searches_for_it(monkeypatch, said):
    import asyncio

    from test_volume_dec22 import client, send, until

    did = []
    monkeypatch.setattr("tantis.server.session.sys.platform", "darwin")
    monkeypatch.setattr(playing, "change", lambda browser: did.append(browser) or "Opened the tab \u201cFrogs\u201d")

    async def go():
        async with client("drive", platform="macos", drive_consent=True) as (ws, s):
            await send(ws, "input.text.append", text=said)
            done = await until(ws, "task.updated", state="done")
            await asyncio.wait_for(s.job, 3)
            return done["summary"]

    assert asyncio.run(go()) == "Opened the tab \u201cFrogs\u201d" and did == [""]
