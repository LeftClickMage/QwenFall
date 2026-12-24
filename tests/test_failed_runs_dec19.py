"""What went wrong in the owner's runs of 19 December 2026."""

import asyncio
from types import SimpleNamespace

import pytest

from qwenfall import instant
from qwenfall.act.executor import ExecResult
from qwenfall.brain.loop import without_placeholder
from qwenfall.brain.prompt import acts_on_it, page_is_here, scrolls_to_find
from qwenfall.brain.videos import Age, hunt_for, videos_on
from qwenfall.commands import parse_line, tidy_scroll
from qwenfall.server.dispatch import stale
from qwenfall.server.session import Session
from qwenfall.websites import results_address, site_search
from brain_host import as_brain_host
from test_background_recovery import ack, client, frame, planner, refuse, send, until
from test_brain import _live, _screen_moves_after_each_action

IMDB = (
    "Can you look up Christopher Nolan on IMDb? Make sure to press on the website and open his IMDb page and then "
    "summarize his most recent films and then put it in this note that I have open right now."
)


def drive(monkeypatch, task, replies, refused, front):
    """Runs `replies` in Drive. `refused`: line -> error for the first time it is sent; `front`: the app in
    front after a line. Returns the lines sent, what the planner was told, and whether the run was stopped."""
    as_brain_host(monkeypatch, "macos")
    monkeypatch.setattr("qwenfall.brain.loop.FRONT_WAIT_S", 0.2)
    seen, sent = [], []
    planner(monkeypatch, replies, seen)
    refused = dict(refused)

    async def run():
        async with client("drive", platform="macos", drive_consent=True) as (ws, s):
            s.cfg.provider = "openrouter:test/planner"
            s.cfg.app_response_timeout_s = 0.01
            s.confirmations = False
            seq = 18
            await send(ws, "client.state", frontmost_app="Notes")
            await send(ws, "input.text.append", text=task)
            while not s.stopped:
                try:
                    c = (await until(ws, "computer.commands"))["cmds"][0]
                except TimeoutError:
                    break
                sent.append(c["line"])
                if c["line"] in front:
                    await send(ws, "client.state", frontmost_app=front[c["line"]])
                error = refused.pop(c["line"], None)
                await (refuse(ws, c, error) if error else ack(ws, c))
                await ws.send(frame(seq, ("gray", "white", "navy")[seq % 3]))
                await send(ws, "media.frame.meta", seq=seq, display=7, changed_rect=[0, 0, 90, 40])
                seq += 1
                if c["line"].startswith("done"):
                    break
            await asyncio.wait_for(s.job, 5)
            return bool(s.stopped)

    return sent, seen, asyncio.run(run())


def test_typing_on_a_website_does_not_wait_for_an_app_of_that_name(monkeypatch):
    """`open "imdb.com"`, the click on the search field refused as stale, then the words: "imdb.com" was taken
    for an app that had to be in front of Orion, and the task ended."""
    replies = [['open "imdb.com"'], ["click 50 10"], ['type "Christopher Nolan"', "press return"], ['done "ok"']]
    sent, seen, stopped = drive(
        monkeypatch,
        "Find the director on that page",
        replies,
        {"click 50 10": "stale_target"},
        {'open "imdb.com"': "Orion"},
    )
    assert sent == ['open "imdb.com"', "click 50 10", 'type "Christopher Nolan"', "press return", 'done "ok"']
    assert not stopped


def test_an_app_that_does_not_come_to_the_front_is_looked_at_again(monkeypatch):
    replies = [['open "Pages"', 'type "hello"'], ['open "TextEdit"', 'type "hello"'], ['done "ok"']]
    front = {'open "Pages"': "Orion", 'open "TextEdit"': "TextEdit"}
    sent, seen, stopped = drive(monkeypatch, "Write hello in Pages", replies, {}, front)
    assert sent == ['open "Pages"', 'open "TextEdit"', 'type "hello"', 'done "ok"'] and not stopped
    assert '"Pages" is not in front (the frontmost app is "Orion")' in seen[1][1]


def test_keys_that_never_reach_their_app_still_end_the_task(monkeypatch):
    replies = [['open "Pages"', 'type "hello"']] + [[f'type "hello{i}"'] for i in range(6)]
    sent, seen, stopped = drive(monkeypatch, "Write hello in Pages", replies, {}, {'open "Pages"': "Orion"})
    assert sent == ['open "Pages"'] and stopped and len(seen) == 3


RESULTS = "https://www.imdb.com/find/?q=Christopher+Nolan"


@pytest.mark.parametrize(
    "task, page",
    [
        (IMDB, RESULTS),
        ("Look up Christopher Nolan on IMDb", RESULTS),
        ("Open IMDb. Look up Christopher Nolan. Then tell me his newest film.", RESULTS),
        ("Open IMDb and tell me what is new. Then close it.", None),
        ("Look up Mr. Beast on YouTube. Then open IMDb.", None),  # a search for another site
        ("Look up Christopher Nolan on IMDb and open his page. Then read it.", None),
    ],
)
def test_the_search_said_first_opens_its_results(task, page):
    assert results_address("https://www.imdb.com", task) == page


def test_one_search_on_imdb_needs_no_model():
    assert site_search("Look up Christopher Nolan on IMDb") == (RESULTS, "Christopher Nolan")
    assert site_search(IMDB) is None


def test_words_are_held_back_again_when_the_click_on_the_field_was_refused(monkeypatch):
    """Typed into the page itself, each space would scroll it."""
    as_brain_host(monkeypatch, "macos")
    brain, provider, _, _ = _live(
        ['open "imdb.com"\n', 'type "a b"\n', "click 50 10\n", 'type "a b"\n', 'done "x"\n'],
        early_done_threshold=None,
        verify_done=False,
        platform="macos",
        max_turns=5,
    )
    provider.brief = True
    _screen_moves_after_each_action(brain)
    run = brain.executor.execute

    async def execute(cmd, frame):
        return ExecResult(cmd, error="stale_target") if cmd.verb == "click" else await run(cmd, frame)

    brain.executor.execute = execute
    brain.stops_on_refused_line = False
    asyncio.run(brain.run("Find the director on that page"))
    assert [c.raw for c in brain._ran] == ['open "imdb.com"']
    assert "no text field was clicked" in provider.calls[4]["messages"][1].content


@pytest.mark.parametrize("copied", ["summary", "Summary.", "<summary>", "your summary", "..."])
def test_the_placeholder_of_the_prompt_is_not_shown_as_the_summary(monkeypatch, copied):
    """The IMDb run worked, and ended with the word "summary" on the screen."""
    replies = [['open "imdb.com"'], [f'done "{copied}"']]
    sent, _, stopped = drive(monkeypatch, "Show me that page", replies, {}, {'open "imdb.com"': "Orion"})
    assert sent == ['open "imdb.com"', 'done "Done"'] and not stopped


@pytest.mark.parametrize("line", ['done "summary saved in a new note"', 'done "answered"', 'type "summary"'])
def test_a_real_summary_stays(line):
    cmd = parse_line(line)
    assert without_placeholder(cmd) is cmd


@pytest.mark.parametrize(
    "text, line",
    [
        ("Quit fade in.", 'quit "fade in"'),
        ("Okay, quit the Fade In app for me", 'quit "Fade In"'),
        ("Quit Fade-In", 'quit "Fade-In"'),
        ("Open fade in.", 'open "fade in"'),
    ],
)
def test_an_app_whose_name_ends_in_in(text, line):
    """ "Quit fade in." went to the model, which clicked around for 55 seconds."""
    assert instant.plan(instant.match(text, platform="macos", app="Fade In"), 64, 48) == [line]


@pytest.mark.parametrize(
    "text", ["quit Safari in a minute", "quit Fade In and Notes", "open the file in Preview", "open Fade In and write"]
)
def test_more_than_an_app_name_is_still_a_task(text):
    assert instant.match(text, platform="macos", app="Fade In") is None


def scrolled(monkeypatch, line):
    """The line the app gets for a small model's `line`, on a 1568 x 1018 picture of the screen."""
    as_brain_host(monkeypatch, "macos")
    brain, provider, _, _ = _live("", platform="macos")
    provider.brief = True
    cmd = parse_line(line, width=1568, height=1018)
    return brain._over_the_page(cmd, SimpleNamespace(width=1568, height=1018)).raw


@pytest.mark.parametrize(
    "line, sent",
    [
        # 19 December, YouTube: the last row of the screen, where the hidden Dock comes up.
        ("scroll 784 1016 0 200", "scroll 784 509 0 814"),
        ("scroll 784 1016 0 -200", "scroll 784 509 0 -814"),
        ("scroll 0 0 500 200", "scroll 784 509 0 814"),  # 17 December: the corner, and sideways too
        ("scroll 200 1016 0 900", "scroll 200 509 0 900"),  # over a sidebar: it stays over it
        ("scroll 300 400 0 900", "scroll 300 400 0 900"),
        ("scroll 300 400 300 0", "scroll 300 400 300 0"),
        ("click 784 1016", "click 784 1016"),  # the Dock can be clicked
    ],
)
def test_a_small_models_scroll_lands_on_the_page(monkeypatch, line, sent):
    assert scrolled(monkeypatch, line) == sent


def test_a_larger_models_scroll_is_its_own(monkeypatch):
    as_brain_host(monkeypatch, "macos")
    brain, _, _, _ = _live("", platform="macos")
    cmd = parse_line("scroll 784 1016 0 200", width=1568, height=1018)
    assert brain._over_the_page(cmd, SimpleNamespace(width=1568, height=1018)) is cmd


def test_a_scroll_runs_although_the_page_under_it_moves():
    """Four of nine scrolls were refused: "the screen moved while you were thinking"."""
    page = SimpleNamespace(width=64, height=48, meta={"display": 7}, t=0.0, jpeg=b"one")
    later = SimpleNamespace(width=64, height=48, meta={"display": 7}, t=3.0, jpeg=b"two")
    other = SimpleNamespace(width=80, height=48, meta={"display": 7}, t=3.0, jpeg=b"two")
    line = parse_line("scroll 30 20 0 400")
    assert not stale(line, page, later, 3.0)
    assert stale(line, page, other, 3.0)  # another screen


def test_the_scroll_that_is_sent_is_the_corrected_one(monkeypatch):
    as_brain_host(monkeypatch, "macos")
    brain, provider, _, _ = _live(["scroll 5 5 0 40\n", 'done "x"\n'], early_done_threshold=None, platform="macos")
    provider.brief = True
    _screen_moves_after_each_action(brain)
    asyncio.run(brain.run("Scroll down and find the newest video"))
    frame = brain.ring.newest()
    line = f"scroll {frame.width // 2} {frame.height // 2} 0 {round(0.8 * frame.height)}"
    assert [c.raw for c in brain._ran if c.verb == "scroll"] == [line]


def test_the_app_is_told_not_to_refuse_a_scroll(monkeypatch):
    items = []
    real = Session.request

    async def request(self, *args, **kw):
        items.extend(kw.get("cmds", []))
        return await real(self, *args, **kw)

    monkeypatch.setattr(Session, "request", request)
    replies = [["scroll 30 20 0 400"], ["click 30 20"], ['done "ok"']]
    sent, _, stopped = drive(monkeypatch, "Scroll down and press the first one", replies, {}, {})
    assert sent == ["scroll 30 20 0 400", "click 30 20", 'done "ok"'] and not stopped
    assert [(i["line"], i.get("checked")) for i in items[:2]] == [("scroll 30 20 0 400", True), ("click 30 20", None)]


@pytest.mark.parametrize(
    "task, words",
    [
        ("Can you go on YouTube and find me Mr. Who's the Boss first video?", None),  # opened the results for "Mr"
        ("Open YouTube and look up Mr. Who's the Boss and press on his first video", None),
        ("Open YouTube. Look up Dr. Mike. Then play his newest video.", "Dr.+Mike"),
        ("Look up St. Vincent on YouTube. Then play a song.", "St.+Vincent"),
    ],
)
def test_the_dot_of_a_title_does_not_end_the_search(task, words):
    page = f"https://www.youtube.com/results?search_query={words}" if words else None
    assert results_address("https://www.youtube.com", task) == page


@pytest.mark.parametrize(
    "line, meant",
    [
        ("scroll 0 1000 200", "scroll 0 1000 0 200"),  # 11:37, refused at all ten turns
        ("scroll 500 300", "scroll 500 500 0 300"),
        ("scroll down", "scroll 500 500 0 600"),
        ("scroll up 400", "scroll 500 500 0 -400"),
        ('scroll {"point_2d": [400, 300]} 250', "scroll 400 300 0 250"),
        ("scroll 500 500 0 300", "scroll 500 500 0 300"),
        ("scroll 500 500 1000 200", "scroll 500 500 1000 200"),
        ("scroll to the comments", "scroll to the comments"),
        ("scroll left", "scroll left"),
        ("click 5 5", "click 5 5"),
    ],
)
def test_a_scroll_with_numbers_missing_is_read(line, meant):
    assert tidy_scroll(line) == meant


MONTHS = (
    "I'm on YouTube right now, so don't open a new one. Scroll down and find me a video by him posted five months ago."
)
OPENED = "I have YouTube opened up right now, so do not open it up. Scroll down and find me a video that was posted five months ago."


@pytest.mark.parametrize(
    "task, seeks, here, acts",
    [
        (MONTHS, True, True, False),
        (OPENED, True, True, False),
        ("I'm on YouTube. Scroll down, find the video he posted five months ago and play it.", True, True, True),
        ("Open Reddit, scroll down and find a post about cats", True, False, False),
        ("Scroll down until you see the comments", True, True, False),
        ("Scroll until you reach the end", False, True, False),
        ("Scroll down", False, True, False),
        ("Find me a good pizza place", False, False, False),
    ],
)
def test_what_is_scrolled_for(task, seeks, here, acts):
    assert (scrolls_to_find(task), page_is_here(task), acts_on_it(task)) == (seeks, here, acts)


ABOUT = "I'm on YouTube right now. Scroll down and find me the video about phone 15."


def seek(monkeypatch, task, found, script="", moves=True, **cfg):
    """Runs `task` for a small model that says `found[i]` about screen i."""
    as_brain_host(monkeypatch, "macos")
    looks = []

    async def find_on_page(provider, frame, task):
        looks.append(frame.seq)
        return found[min(len(looks), len(found)) - 1]

    monkeypatch.setattr("qwenfall.brain.loop.find_on_page", find_on_page)
    brain, provider, _, _ = _live(
        script, early_done_threshold=None, verify_done=False, platform="macos", coordinate_space="norm1000", **cfg
    )
    provider.brief = True
    if moves:
        _screen_moves_after_each_action(brain)
    result = asyncio.run(brain.run(task))
    return result, [c.verb for c in brain._ran], provider.calls, looks


def test_it_stops_where_the_video_is(monkeypatch):
    result, ran, calls, _ = seek(monkeypatch, ABOUT, ["", "", "Phone 15"])
    assert (result.status, result.summary) == ("done", "Found it: Phone 15")
    assert ran == ["scroll", "scroll"] and not calls  # the model only looked


def test_looking_further_does_not_use_up_the_turns(monkeypatch):
    result, ran, _, looks = seek(monkeypatch, ABOUT, [""] * 8 + ["Phone 15"], max_turns=2)
    assert result.status == "done" and len(ran) == 8 and len(looks) == 9


def test_it_says_so_when_it_is_not_there(monkeypatch):
    result, ran, _, _ = seek(monkeypatch, ABOUT, [""])
    assert (result.status, result.summary) == ("asked", "I scrolled through 20 screens and did not find it.")
    assert len(ran) == 20


def test_the_end_of_the_page_ends_it(monkeypatch):
    result, ran, _, _ = seek(monkeypatch, ABOUT, [""], moves=False)
    assert (result.status, result.summary) == ("asked", "I scrolled to the end of the page and did not find it.")
    assert ran == ["scroll", "scroll"]


def test_the_model_goes_on_once_it_is_found(monkeypatch):
    task = "I'm on YouTube. Scroll down, find the one about phone 15 and play it."
    result, ran, calls, _ = seek(monkeypatch, task, ["", "Phone 15"], ["click 500 500\n", 'done "playing"\n'])
    assert result.status == "done" and ran == ["scroll", "click"]
    first, then = (c["messages"][1].content for c in calls)
    assert 'on the screen now: "Phone 15". Do not scroll any further.' in first
    assert '"Phone 15" was found and clicked' in then and "scroll 500 500" not in first + then


def test_the_log_names_a_line_that_was_not_understood(monkeypatch, capfd):
    drive(monkeypatch, "Press the first one", [["click secret words", "click 4 nowhere"], ['done "ok"']], {}, {})
    err = capfd.readouterr().err
    assert "line not understood: click" in err and "nowhere" not in err


YEAR = "Can you open up a YouTube and find MrBeast video that was posted at least one year ago?"
PAGE = 'open "https://www.youtube.com/@MrBeast/videos"'


@pytest.mark.parametrize(
    "task, name, days, how",
    [
        (YEAR, "MrBeast", 365, "min"),
        ("find a mrbeast video that was atleast 1 year ago", "mrbeast", 365, "min"),
        ("Find me a Mr. Who's the Boss video from over two years ago", "Mr. Who's the Boss", 730, "min"),
        ("Find one of Marques Brownlee's videos from the last month", "Marques Brownlee", 30, "max"),
        ("Find a video from two weeks ago by MrBeast and play it", "MrBeast", 14, "is"),
        ("Look up MrBeast, go to his channel, go to videos and find one from 2 years ago", "MrBeast", 730, "is"),
        (MONTHS, "", 152, "is"),
    ],
)
def test_a_video_of_some_age(task, name, days, how):
    hunt = hunt_for(task)
    assert (hunt.name, int(hunt.age.days), hunt.age.how) == (name, days, how)


@pytest.mark.parametrize(
    "task",
    [
        "Find MrBeast 7 days stranded video",
        "Find the video I took a year ago",
        "Find a TikTok video from a year ago",
        "What happened a year ago?",
    ],
)
def test_no_video_of_some_age(task):
    assert hunt_for(task) is None


@pytest.mark.parametrize(
    "age, fits, not_fits",
    [
        (Age(365, "min"), ["1y ago", "1 year ago", "2y ago", "12 months ago"], ["11mo ago", "3d ago", "no age"]),
        (Age(5 * 365 / 12, "is"), ["5mo ago", "5 months ago"], ["4mo ago", "6mo ago", "5d ago", "1y ago"]),
        (Age(365 / 12, "max"), ["3 hours ago", "3w ago", "1mo ago"], ["2mo ago"]),
    ],
)
def test_ages_as_youtube_writes_them(age, fits, not_fits):
    assert [age.fits(x) for x in fits + not_fits] == [True] * len(fits) + [False] * len(not_fits)


def test_a_made_up_row_at_the_bottom_is_left_out():
    class Reader:
        async def stream(self, *a, **kw):
            yield "One | 1.2M views 2mo ago\nTwo | Part 2 | 3mo ago\nno age here\nMade up | 1mo ago"

    frame = SimpleNamespace()
    assert asyncio.run(videos_on(Reader(), frame, True)) == [("One", "2mo ago"), ("Two | Part 2", "3mo ago")]
    assert len(asyncio.run(videos_on(Reader(), frame, False))) == 3


def hunt(monkeypatch, task, kinds, screens, script="", creator=True, handle="ryan", titles=(), **cfg):
    """Runs `task` for a small model that says these kinds of page, and reads these lists on them."""
    as_brain_host(monkeypatch, "macos")
    kinds, screens = list(kinds), list(screens)

    def says(name, answer):
        async def said(*a):
            return answer()

        monkeypatch.setattr(f"qwenfall.brain.loop.{name}", said)

    says("is_creator", lambda: creator)
    says("first_handle", lambda: handle)
    says("page_kind", lambda: kinds.pop(0) if len(kinds) > 1 else kinds[0])
    says("videos_on", lambda: screens.pop(0) if len(screens) > 1 else screens[0])
    opened = list(titles)
    says("open_title", lambda: opened.pop(0) if opened else "")  # "": it could not be read

    async def split(_provider, name):
        return name, ""

    monkeypatch.setattr("qwenfall.brain.loop.name_and_topic", split)
    monkeypatch.setattr("qwenfall.brain.steps.same_picture", lambda *a: False)
    brain, provider, _, _ = _live(
        script, early_done_threshold=None, verify_done=False, platform="macos", coordinate_space="norm1000", **cfg
    )
    provider.brief = True
    _screen_moves_after_each_action(brain)
    result = asyncio.run(brain.run(task))
    return result, [c.raw for c in brain._ran], provider.calls


def rows(*ages):
    return [(f"Video {a}", a) for a in ages]


NEW, MID = rows("3d ago", "3w ago", "1mo ago"), rows("8mo ago", "9mo ago", "10mo ago", "11mo ago", "11mo ago")
OLD = rows("11mo ago", "1y ago", "1y ago", "1y ago", "1y ago", "1y ago", "2y ago")


def test_it_goes_to_the_creators_videos_and_down_to_one_that_old(monkeypatch):
    """It searched for "MrBeast" and clicked the first video it saw, of someone else and four months old."""
    result, ran, calls = hunt(monkeypatch, YEAR, ["loading", "videos"], [NEW, MID, OLD], max_turns=3)
    assert (result.status, result.summary) == ("done", "Found it: Video 1y ago (1y ago)")
    assert ran[0] == PAGE and [r.split()[0] for r in ran[1:]] == ["scroll", "scroll"] and not calls
    # Quickly past the new ones, then a screen at a time.
    assert int(ran[1].split()[4]) == 1800 > int(ran[2].split()[4])


def test_a_channel_with_another_address_is_looked_up(monkeypatch):
    task = "Find a Ryan Trahan video that is at least a year old"
    _, ran, calls = hunt(monkeypatch, task, ["missing", "missing", "channels", "videos"], [OLD])
    assert ran == [
        'open "https://www.youtube.com/@RyanTrahan/videos"',
        'open "https://www.youtube.com/results?search_query=Ryan+Trahan&sp=EgIQAg%253D%253D"',
        'open "https://www.youtube.com/@ryan/videos"',
    ]
    assert not calls


def test_the_model_goes_on_when_there_is_no_such_page(monkeypatch):
    _, _, calls = hunt(monkeypatch, YEAR, ["missing", "missing", "channels", "missing"], [[]], ['done "x"\n'])
    assert "This page does not show the videos." in calls[0]["messages"][1].content


def test_a_topic_is_searched_for(monkeypatch):
    task = "Find a funny cat video from two years ago"
    _, ran, _ = hunt(monkeypatch, task, ["videos"], [rows("3d ago", "2y ago", "1y ago")], creator=False)
    assert ran == ['open "https://www.youtube.com/results?search_query=funny+cat"']


def test_a_video_in_the_last_row_is_looked_at_again(monkeypatch):
    """That row may be cut off, and the model then makes the age up."""
    last = rows("10mo ago", "10mo ago", "11mo ago", "11mo ago", "1y ago", "1y ago")
    result, ran, _ = hunt(monkeypatch, YEAR, ["videos"], [last, OLD])
    assert result.status == "done" and [r.split()[0] for r in ran] == ["open", "scroll"]
    assert int(ran[1].split()[4]) == 280  # a little: it stays on the screen


def test_a_slow_page_is_not_a_missing_one(monkeypatch):
    _, ran, _ = hunt(monkeypatch, YEAR, ["missing", "videos"], [OLD])
    assert ran == [PAGE]


def test_it_says_how_far_back_it_looked(monkeypatch):
    task = "Find a MrBeast video from 2 months ago"
    result, ran, _ = hunt(monkeypatch, task, ["videos"], [rows("3mo ago", "4mo ago")])
    assert result.status == "asked" and ran == [PAGE]
    assert result.summary == "I looked through MrBeast's videos, back to 4mo ago, and found none that fits."


def test_it_is_played_when_asked(monkeypatch):
    task = "Play a MrBeast video from at least a year ago"
    result, ran, calls = hunt(monkeypatch, task, ["videos"], [OLD], ["click 500 500\n", 'done "playing"\n'])
    assert result.status == "done" and [r.split()[0] for r in ran] == ["open", "click"]
    assert "Click its picture now" in calls[0]["messages"][1].content


def test_his_videos_are_the_page_that_is_open(monkeypatch):
    result, ran, _ = hunt(monkeypatch, MONTHS, ["other"], [rows("5mo ago", "6mo ago")])
    assert result.summary == "Found it: Video 5mo ago (5mo ago)" and not ran
