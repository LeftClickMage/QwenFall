"""23 December: everything has to work in Zen as it does in Safari. What was found when each command was spoken to a
copy of Zen 1.27.1, in compact mode (its sidebar hidden) and with the sidebar showing."""

import asyncio
from types import SimpleNamespace

import pytest

from qwenfall import engines, floating, instant, placing
from qwenfall.brain import exam as ex
from qwenfall.brain import steps
from test_dec20_evening import Page


@pytest.mark.parametrize("name, engine", [("Zen", "gecko"), ("Firefox", "gecko"), ("Firefox Developer Edition", "gecko"), ("Zen Twilight", "gecko"), ("Safari", "webkit"), ("Safari Technology Preview", "webkit"), ("Orion", "webkit"), ("Helium", "chromium"), ("Google Chrome", "chromium"), ("", ""), (None, "")])
def test_the_engine(name, engine):
    assert engines.engine(name) == engine


def test_a_private_window_has_another_key_in_zen():
    keys = lambda app: instant.match("open a private window", platform="macos", app=app).keys  # noqa: E731
    assert keys("Zen") == keys("Firefox") == ("cmd", "shift", "p")
    assert keys("Safari") == keys("Helium") == ("cmd", "shift", "n")


@pytest.mark.parametrize("app", ["Zen", "Orion", "Helium", "Safari"])
def test_a_new_tab_in_a_browser_that_is_named(app):
    assert instant.match(f"open a new tab in {app}", platform="macos", app="Notes") == instant.Intent("new", text=app, keys=("cmd", "t"))


def test_an_address_is_typed_in_zen():
    """From outside, Zen puts it in a little window without tabs."""
    lines = engines.typed_open("Zen", "https://gemini.google.com")
    assert lines == ["press cmd+t", 'type "https://gemini.google.com "', "press return"]
    assert engines.typed_open("Safari", "https://gemini.google.com") is engines.typed_open("Zen", "mailto:sam@example.com") is None


@pytest.mark.parametrize("front, mode, typed", [("Zen", "drive", True), ("Zen", "background", False), ("Notes", "drive", False), ("Safari", "drive", False)])
def test_gemini_in_this_window(front, mode, typed):
    """Only where the keys reach that window: it is in front, and QwenFall has the keyboard."""
    from qwenfall.server.session import Session

    ran = []

    class Brain:
        timings, confirmed, interrupted = [], [], SimpleNamespace(is_set=lambda: False)

        async def raw(self, lines, browser=""):
            ran.extend(lines)
            self.timings = [SimpleNamespace(extra={}) for _ in lines]

    async def nothing(*_a, **_k):
        return None

    s = SimpleNamespace(cfg=SimpleNamespace(max_seconds=5), fresh=nothing, ring=SimpleNamespace(newest=lambda: SimpleNamespace(width=1000, height=800)), pointer_px=lambda _f: None, mode=mode, target_app=None, comes_to_front=nothing, state={"frontmost_app": front}, direct_brain=lambda _d: Brain(), publish_tasks=nothing, searches_instead=lambda *_a: False, tasks=SimpleNamespace(note=lambda *_a: None, done=lambda *_a: None), stopped=set(), remember=lambda *_a: None, telemetry=None, label=nothing, clock=SimpleNamespace(now=lambda: 0), emit=nothing, INSTANT_ERRORS={}, quit_said=None, close_said="")
    browser = front if instant.is_browser(front) else "Zen"
    asyncio.run(Session.run_instant(s, SimpleNamespace(id=1, title="x"), instant.Intent("open", text="https://gemini.google.com", browser=browser)))
    assert (ran[0] == "press cmd+t") is typed, ran


class Small:
    """Zen's window for picture in picture, as Accessibility lists it."""

    def __init__(self, title="Picture-in-Picture"):
        self.pressed = []
        self.window = {"AXRole": "AXWindow", "AXTitle": title, "size": (600, 338), "AXChildren": [{"AXRole": "AXGroup", "AXChildren": [{"AXRole": "AXButton", "AXDOMIdentifier": i, "AXDescription": d} for i, d in (("close", "Close"), ("unpip", "Send back to tab"), ("playpause", "Play"))]}]}


@pytest.fixture
def small(monkeypatch):
    s = Small("Bild-im-Bild")  # the title is translated, the ids are not
    page = {"AXRole": "AXWindow", "AXDocument": "https://example.com", "size": (1200, 900), "AXChildren": [{"AXRole": "AXButton", "AXDOMIdentifier": "unpip"}]}
    app = {"AXWindows": [page, s.window]}
    zen = SimpleNamespace(processIdentifier=lambda: 7, localizedName=lambda: "Zen")

    def press(el, _what):
        s.pressed.append(el["AXDOMIdentifier"])
        app["AXWindows"] = [page]

    for module in (floating, placing):
        monkeypatch.setattr(module, "_get", lambda el, what: el.get(what))
    monkeypatch.setattr(floating, "_size", lambda el: el.get("size", (0, 0)))
    monkeypatch.setattr(floating, "_agent_windows", lambda: [])
    monkeypatch.setitem(__import__("sys").modules, "ApplicationServices", SimpleNamespace(AXUIElementCreateApplication=lambda _pid: app, AXUIElementPerformAction=press))
    return s, zen


@pytest.mark.parametrize("what, button, said", [("close", "close", "Closed picture in picture"), ("back", "unpip", "Put the video back on its page")])
def test_the_small_window_of_zen(small, what, button, said):
    s, zen = small
    assert floating._leave(what, [zen]) == said and s.pressed == [button]


def test_the_small_window_is_never_the_one_that_is_moved(small):
    s, _ = small
    page = {"AXRole": "AXWindow", "AXSubrole": "AXStandardWindow", "AXDocument": "https://example.com"}
    s.window["AXSubrole"] = "AXStandardWindow"
    assert placing._window({"AXFocusedWindow": s.window, "AXWindows": [s.window, page]}) is page


def test_no_small_window_in_zen(small):
    s, zen = small
    floating._leave("close", [zen])
    with pytest.raises(floating.PlacingError, match="No video is in picture in picture"):
        floating._leave("close", [zen])


@pytest.mark.parametrize("text", ["One marble is drawn at random. A) 1 B) 2", "Two cards are drawn from a deck. A) 1 B) 2", "Round it to 3 significant figures. A) 1 B) 2", "It can be shown that x > 0. A) 1 B) 2", "Six people sit at a round table. A) 1 B) 2", "Find the image of the unit square under T. A) 1 B) 2"])
def test_a_question_in_words_brings_no_screenshot(text):
    assert not ex.needs_picture(text)


@pytest.mark.parametrize("text", ["The region drawn below has the area A) 1 B) 2", "The triangle as drawn has A) 1 B) 2", "Which graph is right? A) 1 B) 2", "The table gives f(x). A) 1 B) 2", "The vector field is shown. A) 1 B) 2"])
def test_a_question_with_a_figure_does(text):
    assert ex.needs_picture(text)


@pytest.mark.parametrize("texts, buttons, address, back", [
    (["You finished the exam", "Well done."], ["Next question"], "https://a.example/2", False),
    (["Your score: 4 of 5"], [], "https://a.example/2", False),
    (["Welcome to the practice site"], [], "https://a.example/1", False),  # the address is the same: "back" would leave the exam
    (["Welcome to the practice site"], [], "https://a.example/2", True),  # the front page: as before
    (["You finished the last lesson"], ["Submit"], "https://a.example/2", True),
])  # fmt: skip
def test_no_back_after_the_last_question(monkeypatch, texts, buttons, address, back):
    page = Page("Solve every question", controls=[])

    async def read():
        return texts, buttons

    async def where():
        return address

    async def none(*_a, **_k):
        return None

    page.page_text, page.page_address, page.frontmost_app, page.exam_left = read, where, lambda: "Zen", None
    monkeypatch.setattr(page, "_question_number", none)
    page.ring = SimpleNamespace(newest=lambda: page.frame, wait_for=none)
    monkeypatch.setattr(steps, "same_picture", lambda *_a: False)

    async def frame(*_a, **_k):
        return page.frame

    monkeypatch.setattr(page, "_new_frame", frame)
    e = ex.Exam(9, True, number=5, stage="moved", address="https://a.example/1")
    e.before = page.frame
    lines = asyncio.run(page._exam_moved(e, page.frame))
    assert (lines == "press cmd+[") is back, lines


@pytest.mark.parametrize("window, line", [
    (None, "scroll 640 400 0 544"),
    ([0, 0, 640, 800], "scroll 320 400 0 544"),  # beside the middle of the screen: what lay there was scrolled
    ([640, 400, 640, 400], "scroll 960 600 0 272"),  # half as high: the page is too
    ([-300, 0, 640, 800], "scroll 170 400 0 544"),
    ([1200, 0, 640, 800], "scroll 640 400 0 544"),  # hardly any of it is on the screen
])  # fmt: skip
def test_a_scroll_goes_to_the_window_in_front(window, line):
    assert instant.plan(instant.match("scroll down"), 1280, 800, None, window) == [line]


def test_a_scroll_stays_at_the_pointer():
    down = instant.match("scroll down")
    assert instant.plan(down, 1280, 800, (900, 100), [0, 0, 640, 400]) == ["scroll 900 100 0 544"]  # another window is meant
    assert instant.plan(down, 1280, 800, (100, 100), [0, 0, 640, 400]) == ["scroll 100 100 0 272"]


def test_pinned_tabs_at_the_top_are_no_sidebar():
    from qwenfall.brain import sheet

    def el(role, said, x, y, w=60, h=20, **kw):
        return dict(role=role, x=x, y=y, w=w, h=h, enabled=True, **{"value" if role == "AXStaticText" else "title": said}, **kw)

    page = [el("AXStaticText", "1. What is the chemical symbol for water?", 60, 172, 300), *(el("AXRadioButton", c, 78, 196 + 25 * i, 500, value="0") for i, c in enumerate(("CO2", "H2O", "O2")))]
    pinned = [el("AXRadioButton", f"Mail {i}", 7 + 29 * i, 81, 28, 28, value="0", id="TabBarTab?isNarrow=true&isPinned=true") for i in range(4)]
    area = (4, 34, 593, 941)
    (item,) = sheet.read_items([*pinned, *page], 1568, 1018, area)
    assert [c for c, _ in item.choices] == ["CO2", "H2O", "O2"] and sheet.browser_tabs([*pinned, *page], area) == 0
    beside = [el("AXRadioButton", f"Tab {i}", 12, 160 + 36 * i, 190, 34, value="0") for i in range(4)]  # Zen's
    assert sheet.browser_tabs([*beside, *page], area) == 202


def test_an_open_video_is_known_by_its_buttons():
    def el(name, x, y, role="AXButton"):
        return dict(role=role, title=name, x=x, y=y, w=40, h=30)

    player = [el("Pause (k)", 120, 700), el("Full screen (f)", 900, 700)]
    beside = el("Sponsored", 1100, 200, "AXStaticText")  # in the list of videos
    assert instant.video_open([*player, beside]) and instant.video_open([el("Play keyboard shortcut k", 120, 700), player[1]])
    assert not instant.video_open([*player, el("Sponsored · 1 of 2", 130, 640, "AXStaticText")])
    assert not instant.video_open([*player, el("Skip", 800, 600)]) and not instant.video_open([el("Pause", 1, 1)]) and not instant.video_open(None)
