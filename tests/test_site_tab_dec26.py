"""26 December: "failed to open youtube tab in zen". "Tab" was no part of a site's name and "in Zen" none either, so the small
model looked for it in the picture. The tabs and windows here are made up."""

import asyncio
from types import SimpleNamespace

import pytest

from qwenfall import fronting, instant, site_tab
from qwenfall.fronting import Window
from qwenfall.wordings import without_ums

YOUTUBE, GMAIL, WIKIPEDIA = "https://www.youtube.com", "https://mail.google.com", "https://www.wikipedia.org"
SAID = {
    (YOUTUBE, ""): """\
open my YouTube tab
go to my YouTube tab
switch to my YouTube tab
pull up my YouTube tab
bring back my YouTube tab
show me my YouTube tab
bring up the YouTube tab
go back to the YouTube tab
go to the YouTube tab
switch to the YouTube tab
switch back to the YouTube tab
switch over to the YouTube tab
open the YouTube tab
open up the YouTube tab
take me to the YouTube tab
take me back to my YouTube tab
jump to the YouTube tab
get me to the YouTube tab
can you open my YouTube tab
can you please switch to the YouTube tab?
could you go to my YouTube tab please
please open the YouTube tab
um, go to the YouTube tab
okay so, uh, open the YouTube tab
I want to go to my YouTube tab
I want my YouTube tab
I need the YouTube tab
find my YouTube tab
YouTube tab
the YouTube tab please
head over to the YouTube tab
return to the YouTube tab
let me see the YouTube tab
show the YouTube tab
go to the tab with YouTube
switch to the tab with YouTube on it
open the tab that has YouTube
switch tabs to YouTube
change to the YouTube tab
get the YouTube tab
hey can you, like, pull up the YouTube tab real quick
I'd like to see my YouTube tab
would you mind opening my YouTube tab
bring the YouTube tab to the front
open youtube tab
go to youtube tab
open you tube tab
open a YouTube tab
open a new YouTube tab
open a new tab with YouTube
open a new tab and go to YouTube
new tab with YouTube
make a new YouTube tab
open YouTube in a new tab
open YouTube in another tab
start a new tab with YouTube
pull up YouTube in a new tab
go to YouTube in a new tab
open another YouTube tab
I want a new tab with YouTube open
put YouTube in a new tab
open up a new tab for YouTube
new YouTube tab
give me a YouTube tab
can you open a new tab with YouTube on it?""",
    (YOUTUBE, "Zen"): """\
open my YouTube tab in Zen
open YouTube tab in Zen
open the YouTube tab in Zen
open a YouTube tab in Zen
go to my YouTube tab in Zen
switch to the YouTube tab in Zen
pull up the YouTube tab in Zen
bring up my YouTube tab in Zen
show me the YouTube tab in Zen
in Zen, open the YouTube tab
in Zen, go to my YouTube tab
go to Zen and open the YouTube tab
open Zen and go to the YouTube tab
open the YouTube tab on Zen
open the YouTube tab in Zen browser
open the YouTube tab in the Zen browser
can you open the YouTube tab in Zen?
could you please switch to my YouTube tab in Zen
um open the, uh, YouTube tab in Zen
open YouTube in Zen
open YouTube on Zen
open YouTube in the Zen browser
go to YouTube in Zen
pull up YouTube in Zen
open YouTube in a new tab in Zen
open a new tab in Zen with YouTube
open a new YouTube tab in Zen
open a new tab with YouTube in Zen
open a new tab in Zen and go to YouTube
use Zen to open YouTube
launch YouTube in Zen
bring up YouTube on Zen please""",
    (YOUTUBE, "Safari"): """\
open my YouTube tab in Safari
open a YouTube tab in Safari
open YouTube in Safari
go to YouTube in Safari
switch to the YouTube tab in Safari
open YouTube in a new Safari tab
open a new tab in Safari with YouTube
open Safari and go to YouTube
in Safari open YouTube""",
    (GMAIL, ""): """\
open my Gmail tab
go to the Gmail tab
switch to my Gmail tab
open a Gmail tab
open Gmail in a new tab
bring back my gmail tab
can you go to my Gmail tab?""",
    (GMAIL, "Zen"): """\
open Gmail in Zen
open the Gmail tab in Zen
switch to my Gmail tab in Zen""",
    (WIKIPEDIA, ""): """\
open the Wikipedia tab
switch to the Wikipedia tab
open Wikipedia in a new tab
new tab with Wikipedia
um, can you pull up my Wikipedia tab""",
    (WIKIPEDIA, "Safari"): """\
open a Wikipedia tab in Safari
open Wikipedia in Safari""",
}
OTHER = """\
close the YouTube tab
close my YouTube tab in Zen
get rid of the YouTube tab
reload the YouTube tab
refresh my YouTube tab
mute the YouTube tab
pin the YouTube tab
unpin the YouTube tab
duplicate the YouTube tab
move the YouTube tab to the left
move the YouTube tab to a new window
bookmark the YouTube tab
open the first video on the YouTube tab
open the second video in my YouTube tab
play the video in the YouTube tab
pause the YouTube tab
search for cats in the YouTube tab
go to the YouTube tab and pause the video
open the YouTube tab and search for lofi music
switch to the YouTube tab and play it
go to the YouTube tab, then close it
open YouTube settings
open YouTube settings in Zen
open YouTube history in a new tab
open his YouTube channel in a new tab
go to the videos tab on YouTube
open the community tab
open the transcript tab
don't open the YouTube tab
never open YouTube in Zen
why is my YouTube tab so slow
what is in my YouTube tab
is there a YouTube tab open
how do I open a new YouTube tab in Zen
summarize the YouTube tab
open every YouTube tab
open all my YouTube tabs
find the YouTube tab that plays music
open the YouTube tab next to the Gmail tab
type YouTube in a new tab
tell Anna to open the YouTube tab
open the link in the YouTube tab
write open YouTube tab in Notes
open the YouTube tab bar
open Google Chrome
open that in Google Chrome
open my current tab in Google Chrome
google chrome from safari
open a new tab in Safari
open YouTube
open Zen
switch to Zen""".splitlines()


@pytest.mark.parametrize("app", ["Zen", "Safari", "Notes"])
def test_a_site_in_a_tab_or_a_browser(app):
    wrong = []
    for (site, browser), lines in SAID.items():
        for said in lines.splitlines():
            got = instant.match(without_ums(said), platform="macos", app=app)
            to = browser or ("" if app == "Notes" else app)
            if got != instant.Intent("open", text=site, browser=to):
                wrong.append((said, got))
    assert not wrong


@pytest.mark.parametrize("said", OTHER)
def test_something_else_is_asked(said):
    assert site_tab.asked(without_ums(said)) is None


@pytest.mark.parametrize(("said", "there"), [
    ("open my YouTube tab", True), ("switch to the YouTube tab in Zen", True), ("go to YouTube in Zen", True), ("open a YouTube tab", False),
    ("open YouTube in Zen", False), ("open a new YouTube tab in Zen", False), ("open YouTube in another tab", False),
])  # fmt: skip
def test_whether_an_open_tab_may_be_meant(said, there):
    assert site_tab.asked(said).there is there


def test_the_window_that_shows_it():
    win = lambda i, app, title: Window(i, i, app, title, 0, 39, 1800, 1130)  # noqa: E731
    open_ = [win(1, "Safari", "Start Page"), win(2, "Notes", "Ideas - YouTube"), win(3, "Safari", "YouTube tips for potters"), win(4, "Zen", "Frogs of the Amazon - YouTube"),
             win(5, "Safari", "Inbox (3) - Gmail")]  # fmt: skip
    shows = lambda said: getattr(fronting.shows_site(open_, site_tab.asked(said)), "id", None)  # noqa: E731
    assert (shows("go to my YouTube tab"), shows("go to my YouTube tab in Zen"), shows("go to my YouTube tab in Safari"), shows("go to the Gmail tab"), shows("go to the Reddit tab")) == (4, 4, None, 5, None)


@pytest.mark.parametrize(("front", "says"), [
    ("Zen", ["press cmd+t", 'type "https://www.youtube.com "', "press return"]),
    ("Notes", ['open "Zen"', "press cmd+t", 'type "https://www.youtube.com "', "press return"]),
])  # fmt: skip
def test_zen_comes_forward_first(front, says):
    """An address from another app opens in a little window there, without tabs."""
    from qwenfall.server.session import Session

    ran = []

    class Brain:
        timings, confirmed, interrupted = [], [], SimpleNamespace(is_set=lambda: False)

        async def raw(self, lines, browser=""):
            ran.extend(lines)
            self.timings = [*self.timings, *(SimpleNamespace(extra={}) for _ in lines)]
            return True

    async def nothing(*_a, **_k):
        return None

    s = SimpleNamespace(cfg=SimpleNamespace(max_seconds=5), fresh=nothing, ring=SimpleNamespace(newest=lambda: SimpleNamespace(width=1000, height=800)), pointer_px=lambda _f: None, mode="drive", target_app=None, state={"frontmost_app": front}, direct_brain=lambda _d: Brain(), comes_to_front=nothing, publish_tasks=nothing, searches_instead=lambda *_a: False, tasks=SimpleNamespace(note=lambda *_a: None, done=lambda *_a: None), stopped=set(), remember=lambda *_a: None, telemetry=None, label=nothing, clock=SimpleNamespace(now=lambda: 0), emit=nothing, INSTANT_ERRORS={}, quit_said=None, close_said="")
    asyncio.run(Session.run_instant(s, SimpleNamespace(id=1, title="x"), instant.match("open my YouTube tab in Zen", platform="macos", app=front)))
    assert ran == says
