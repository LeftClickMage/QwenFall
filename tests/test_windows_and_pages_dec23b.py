"""Windows and pages, gone through on 23 December: which window or app is meant, and what is left behind when macOS
does not do it. The windows, apps and Accessibility here are all made up; nothing on the screen is touched."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from qwenfall import closing, floating, instant, leading, passing, placing
from qwenfall.commands import parse_line
from qwenfall.safety.gate import SafetyGate
from qwenfall.wordings import without_ums
from brain_host import as_brain_host
from routes import route

APPS = "safari|zen|helium|google chrome|chrome|firefox|notes|messages|mail|finder|microsoft word|word|visual studio code|spotify|zoom|preview|calendar|calculator|music|photos|weather".split("|")
DATA = Path(__file__).parent / "data" / "windows_dec23b_wordings.txt"


@pytest.fixture(autouse=True)
def these_apps(monkeypatch):
    """The same apps on every Mac."""
    monkeypatch.setattr(placing, "installed", lambda: {a: f"/Applications/{a}.app" for a in APPS} | {"zoom": "/Applications/zoom.us.app"})


# ---------------------------------------------------------------- what is asked


def _does(said, app):
    got = route(without_ums(said), app=app)
    return f"{got[1]}:{got[2]}" if got and got[0] == "instant" else ""


def test_the_wordings():
    app, want, wrong, counts = "", "", [], {"=": 0, "!": 0}
    for line in DATA.read_text().splitlines()[1:]:
        if line[0] == "@":
            app = line[2:]
        elif line[0] in "=!":
            want = line
        else:
            got = _does(line, app)
            counts[want[0]] += 1
            if got.startswith(tuple(want[2:].split(","))) if want[0] == "!" else got != want[2:]:
                wrong.append((app, line, got))
    assert counts["="] >= 300 and counts["!"] >= 120 and not wrong


@pytest.mark.parametrize("said, want", [
    ("move this window to the left half so I can see my notes", "place:window left"),  # moved Notes
    ("move this window to the right so I can use Preview", "place:window right"),
    ("so I can see my notes, move this window to the left", ""),
    ("move this window to the left of Notes", ""),
    ("move all windows to the left", ""),  # moved one
    ("take this window out of full screen", ""),  # filled the screen
    ("the window is too big", ""),
    ("move this window a little to the left", ""),
    ("find Notes in the top left corner", ""),
    ("use the calculator on the left", ""),
    ("find Notes and put it on the left half", "place:window left notes"),
    ("drop this in the window", ""),  # closed it
    ("end of the window", ""),
    ("the time window is closing", ""),
    ("should I close this window", ""),
    ("have you closed this window", ""),
    ("I cannot close this window", ""),
    ("press close window", ""),
    ("close Notes' window", "close:close notes"),
    ("clothes this window", "close:close"),
    ("make the pip smaller", ""),  # put a second one there
    ("move the pip to the top right corner", ""),
    ("put this picture in a picture frame", ""),
    ("turn it up in Zen", ""),  # opened the page there
    ("stop it from playing in Safari", ""),
    ("pause this in Zen", ""),
    ("leave it open in Safari", ""),
    ("start this again in Zen", ""),
    ("stop reading this in Safari and open it in Zen", "pass:zen from safari"),
    ("switch this page over to Zen", "pass:zen"),
    ("go to the top in Zen", ""),  # moved Zen's window
    ("take me to the bottom in Zen", ""),
    ("window to the left please", "place:window left"),
    ("window to the left of me is open", ""),
    ("half screen left for this window", "place:window left"),
    ("make this window half the screen on the left", "place:window left"),
    ("window top left", "place:window top-left"),
    ("this page in Safari please", "pass:safari"),
    ("this page in Safari is broken", ""),
    ("open this page in Zen on the left", "place:page left zen"),
    ("open this in Zen and put it on the right half", "place:page right zen"),  # opened Zen, without the page
    ("move this page from Safari to Zen on the right half", "place:page right zen from safari"),
    ("open Zen on the right half of the screen", "place:open right zen"),
])  # fmt: skip
def test_what_was_misread(said, want):
    got = _does(said, "Safari")
    assert got == want or not want and not got.startswith(("place", "close", "quit", "float", "pass"))


def test_a_name_to_type_opens_nothing():
    got = instant.match("type YouTube here", platform="macos", app="Safari")
    assert got is None or got.kind != "open"


# ---------------------------------------------------------------- made-up windows


class El:
    """Something that Accessibility lists; the same only as itself."""

    def __init__(self, **has):
        self.has = has


class App:
    def __init__(self, pid, name, file="", active=False, **has):
        self.pid, self.name, self.file, self.active = pid, name, file or f"/Applications/{name}.app", active
        self.el = El(AXFrontmost=active, **has)

    processIdentifier = lambda self: self.pid  # noqa: E731
    localizedName = lambda self: self.name  # noqa: E731
    bundleIdentifier = lambda self: f"com.example.{self.pid}"  # noqa: E731
    activationPolicy = lambda self: 0  # noqa: E731
    isActive = lambda self: self.active  # noqa: E731
    bundleURL = lambda self: SimpleNamespace(path=lambda: self.file)  # noqa: E731
    activateWithOptions_ = lambda self, _o: True  # noqa: E731


class Mac:
    """The apps that run, what was done, and what happens then (`on`)."""

    def __init__(self, *apps, seen=None):
        self.apps, self.did, self.on, self.error = list(apps), [], {}, {}
        self.seen = [a.pid for a in apps] if seen is None else seen
        self.keys = []


@pytest.fixture
def mac(monkeypatch):
    def start(*apps, seen=None):
        m = Mac(*apps, seen=seen)

        def get(el, name):
            return el.has.get(name) if el is not None else None

        def perform(el, action):
            m.did.append((el, action))
            if (el, action) in m.on:
                m.on[el, action]()
            return 0

        def put(el, name, value):
            m.did.append((el, name, value))
            if name not in el.has.get("fixed", ()):
                el.has[name] = value
            return 0

        def wait(ready, _seconds):
            return next((got for _ in range(2) if (got := ready())), None)

        for module in (placing, closing, passing, floating):
            monkeypatch.setattr(module, "_get", get)
            monkeypatch.setattr(module, "_wait", wait)
        for module in (placing, floating):
            monkeypatch.setattr(module, "_keys", lambda code, _flags: m.keys.append(code))
        monkeypatch.setattr(placing.time, "sleep", lambda _s: None)
        loop = SimpleNamespace(runUntilDate_=lambda _d: None)
        monkeypatch.setitem(sys.modules, "Foundation", SimpleNamespace(NSRunLoop=SimpleNamespace(currentRunLoop=lambda: loop), NSDate=SimpleNamespace(dateWithTimeIntervalSinceNow_=lambda _s: None)))
        front = next((a for a in apps if a.active), None)
        space = SimpleNamespace(runningApplications=lambda: m.apps, frontmostApplication=lambda: front, URLsForApplicationsToOpenURL_=lambda _u: [SimpleNamespace(path=lambda f=f: f) for f in m.browsers])
        m.browsers = [a.file for a in apps]
        screen = SimpleNamespace(origin=SimpleNamespace(x=0, y=0), size=SimpleNamespace(width=1600, height=1000))
        monkeypatch.setitem(sys.modules, "AppKit", SimpleNamespace(
            NSWorkspace=SimpleNamespace(sharedWorkspace=lambda: space), NSURL=SimpleNamespace(URLWithString_=lambda u: u),
            NSScreen=SimpleNamespace(screens=lambda: [SimpleNamespace(frame=lambda: screen, visibleFrame=lambda: screen)]),
        ))  # fmt: skip
        monkeypatch.setitem(sys.modules, "Quartz", SimpleNamespace(
            CGWindowListCopyWindowInfo=lambda *_a: [{"kCGWindowOwnerPID": p, "kCGWindowLayer": 0, "kCGWindowNumber": p, "kCGWindowBounds": {"Height": 500}} for p in m.seen],
            kCGWindowListOptionOnScreenOnly=1, kCGWindowListExcludeDesktopElements=2,
            kCGEventFlagMaskCommand=1, kCGEventFlagMaskAlternate=2, kCGEventFlagMaskShift=4,
        ))  # fmt: skip
        monkeypatch.setitem(sys.modules, "ApplicationServices", SimpleNamespace(
            AXIsProcessTrusted=lambda: True, AXUIElementCreateSystemWide=lambda: None, AXUIElementSetMessagingTimeout=lambda *_a: 0,
            AXUIElementCreateApplication=lambda pid: next(a.el for a in m.apps if a.pid == pid),
            AXUIElementCopyAttributeValue=lambda el, name, _n: (m.error.get(name, 0), None if m.error.get(name) else el.has.get(name)),
            AXUIElementPerformAction=perform, AXUIElementSetAttributeValue=put,
            AXValueCreate=lambda _t, v: v, AXValueGetValue=lambda v, t, _n: (True, SimpleNamespace(x=v[0], y=v[1]) if t == "p" else SimpleNamespace(width=v[0], height=v[1])),
            kAXValueCGPointType="p", kAXValueCGSizeType="s",
        ))  # fmt: skip
        return m

    return start


def window(title="", subrole="AXStandardWindow", close=True, **has):
    w = El(AXRole="AXWindow", AXSubrole=subrole, AXTitle=title, AXPosition=(100, 100), AXSize=(800, 600), **has)
    if close:
        w.has["AXCloseButton"] = El(AXRole="AXButton", AXSubrole="AXCloseButton", AXEnabled=True)
    return w


def closes(m, app, w):
    """The red button of `w` takes it away."""
    m.on[w.has["AXCloseButton"], "AXPress"] = lambda: app.el.has.update(AXWindows=[x for x in app.el.has["AXWindows"] if x is not w])


def pressed(m):
    return [el for el, what, *_ in m.did if what == "AXPress"]


# ---------------------------------------------------------------- which app


def test_an_app_is_found_by_its_file_too(mac):
    code, zoom = App(1, "Code", "/Applications/Visual Studio Code.app"), App(2, "zoom.us")
    mac(code, zoom, App(3, "Notes", active=True))
    assert placing._app("visual studio code", "Notes") is code
    assert placing._app("zoom", "Notes") is zoom
    assert placing._app("", "Notes").pid == 3
    with pytest.raises(placing.PlacingError, match="Spotify is not open"):
        placing._app("spotify", "Notes")


def test_chrome_is_not_canary_and_of_two_the_one_in_use(mac):
    canary, chrome = App(1, "Google Chrome Canary"), App(2, "Google Chrome")
    old, used = App(3, "Zen", "/Volumes/copy/Zen.app"), App(4, "Zen", active=True)
    mac(canary, chrome, old, used)
    assert placing._app("chrome", "") is chrome
    assert placing._app("", "Zen") is used
    assert placing._app("zen browser", "") is used


# ---------------------------------------------------------------- closing


def test_the_window_in_use_is_closed(mac):
    one, two = window('A "quoted" title / 100%'), window("Two")
    app = App(1, "Notes", active=True, AXFocusedWindow=two, AXMainWindow=two, AXWindows=[one, two])
    m = mac(app)
    closes(m, app, two)
    assert closing.main("", "Notes") == "Closed the Notes window" and app.el.has["AXWindows"] == [one]


@pytest.mark.parametrize("subrole", ["AXDialog", "AXFloatingWindow"])
def test_settings_in_front_are_closed_and_not_the_pages_behind(mac, subrole):
    page, settings = window("Page"), window("General", subrole)
    app = App(1, "Safari", active=True, AXFocusedWindow=settings, AXMainWindow=page, AXWindows=[settings, page])
    m = mac(app)
    closes(m, app, settings)
    closing.main("", "Safari")
    assert app.el.has["AXWindows"] == [page]


def test_a_question_in_front_is_left_to_the_user(mac):
    page = window("Page")
    m = mac(App(1, "Safari", active=True, AXFocusedWindow=window("", "AXDialog", close=False), AXMainWindow=page, AXWindows=[page]))
    with pytest.raises(closing.PlacingError, match="asking you something"):
        closing.main("", "Safari")
    assert not pressed(m)


def test_a_window_on_another_desktop_is_not_this_window(mac):
    away = window("Away")
    app = App(1, "Notes", active=True, AXFocusedWindow=away, AXWindows=[away])
    m = mac(app, seen=[99])
    with pytest.raises(closing.PlacingError, match="no open window"):
        closing.main("", "Notes")
    assert not pressed(m)
    closes(m, app, away)
    assert closing.main("notes", "Safari") == "Closed the Notes window"  # by its name it is meant


def test_no_answer_is_not_closed(mac, monkeypatch):
    """A window that asks "Save?" keeps its app from answering: that was reported as closed."""
    w = window("Draft")
    app = App(1, "Notes", active=True, AXFocusedWindow=w, AXWindows=[w])
    m = mac(app)
    m.on[w.has["AXCloseButton"], "AXPress"] = lambda: m.error.update(AXWindows=-25204)
    monkeypatch.setattr(closing, "_running", lambda _pid: True)
    with pytest.raises(closing.PlacingError, match="did not close"):
        closing.main("", "Notes")
    monkeypatch.setattr(closing, "_running", lambda _pid: False)  # it quit with its last window
    assert closing.main("", "Notes") == "Closed the Notes window"


def test_unsaved_work_is_asked_about(mac):
    w = window("Draft", AXChildren=[])
    m = mac(App(1, "TextEdit", active=True, AXFocusedWindow=w, AXWindows=[w]))
    m.on[w.has["AXCloseButton"], "AXPress"] = lambda: w.has["AXChildren"].append(El(AXRole="AXSheet"))
    assert "yours to answer" in closing.main("", "TextEdit")
    with pytest.raises(closing.PlacingError, match="Answer it first"):
        closing.main("", "TextEdit")


def test_only_windows_in_the_dock(mac):
    w = window("Down", AXMinimized=True)
    m = mac(App(1, "Notes", active=True, AXFocusedWindow=w, AXWindows=[w]))
    with pytest.raises(closing.PlacingError, match="no open window"):
        closing.main("", "Notes")
    assert not pressed(m)


# ---------------------------------------------------------------- placing


def test_a_window_goes_to_its_half(mac):
    w, other = window("One"), window("Two")
    m = mac(App(1, "Notes", active=True, AXFocusedWindow=w, AXWindows=[other, w]))
    assert placing.main("window", "right", "", "Notes") == "Moved Notes to the right half of the screen"
    assert (w.has["AXPosition"], w.has["AXSize"]) == ((800, 0), (800, 1000)) and other.has["AXPosition"] == (100, 100)
    assert m.did[-1] == (w, "AXRaise")


def test_a_window_that_stays_gets_its_size_back(mac):
    w = window(fixed=("AXPosition",))
    mac(App(1, "Notes", active=True, AXFocusedWindow=w, AXWindows=[w]))
    with pytest.raises(placing.PlacingError, match="did not let itself be moved"):
        placing.main("window", "right", "", "Notes")
    assert (w.has["AXPosition"], w.has["AXSize"]) == ((100, 100), (800, 600))


def test_a_window_that_cannot_grow_is_not_said_to_fill_the_screen(mac):
    w = window(fixed=("AXSize",))
    mac(App(1, "System Settings", active=True, AXFocusedWindow=w, AXWindows=[w]))
    assert placing.main("window", "fill", "", "System Settings") == "System Settings does not get any bigger than this"


def zen(tabs=None, **has):
    row = [El(AXRole="AXGroup", AXChildren=tabs)] if tabs else []
    w = window("Page", AXDocument="https://example.com/a", AXChildren=[*row, *has.pop("AXChildren", [])], **has)
    return App(1, "Zen", active=True, AXFocusedWindow=w, AXWindows=[w]), w


def test_a_little_window_of_zen_is_moved_as_it_is(mac):
    """One page, no tabs: the key for the sidebar did nothing there, and the request failed."""
    app, w = zen(AXChildren=[El(AXRole="AXToolbar", AXChildren=[El(AXRole="AXButton", AXTitle="Open in Zen")])])
    m = mac(app)
    placing.main("tab", "left", "", "Zen")
    assert w.has["AXSize"] == (800, 1000) and not m.keys


def test_the_sidebar_of_zen_goes_back_when_a_tab_cannot_be_moved(mac):
    app, w = zen()
    m = mac(app)
    tabs = [El(AXSubrole="AXTabButton", AXSelected=i == 0) for i in range(2)]  # without a place: Zen is still sliding them in
    show = placing._keys

    def key(code, flags):
        show(code, flags)
        w.has["AXChildren"] = [El(AXRole="AXGroup", AXChildren=tabs)] if len(m.keys) == 1 else []

    placing._keys = key
    try:
        with pytest.raises(placing.PlacingError):
            placing.main("tab", "left", "", "Zen")
    finally:
        placing._keys = show
    assert len(m.keys) == 2  # shown, and hidden again


def test_no_key_goes_to_another_app(mac):
    app, w = zen(AXChildren=[El(AXRole="AXWebArea", AXChildren=[El(AXRole="AXButton", AXTitle="Play")])])
    app.el.has.update(AXFrontmost=False, fixed=("AXFrontmost",))
    m = mac(app)
    with pytest.raises(placing.PlacingError, match="did not come to the front"):
        placing.main("tab", "left", "", "Zen")
    with pytest.raises(placing.PlacingError, match="did not come to the front"):
        floating.main("on", "", "Zen")
    assert not m.keys


# ---------------------------------------------------------------- a page for another browser


def browsers(mac, monkeypatch, *apps):
    m, opened = mac(*apps), []
    monkeypatch.setattr(passing.subprocess, "run", lambda args, **_k: opened.append(args[1:]) or SimpleNamespace(returncode=0))
    return m, opened


def test_the_page_and_not_the_small_video_is_handed_over(mac, monkeypatch):
    app, w = zen()
    small = window("Picture-in-Picture", AXDocument="chrome://player", AXChildren=[El(AXRole="AXButton", AXDOMIdentifier="unpip")])
    app.el.has.update(AXFocusedWindow=small, AXWindows=[small, w])
    m, opened = browsers(mac, monkeypatch, app)
    m.browsers.append("/Applications/Safari.app")  # which is not running
    assert passing.main("safari", "", "Zen") == "Opened the page from Zen in Safari"
    assert opened == [["-a", "/Applications/Safari.app", "https://example.com/a"]]


def test_the_window_in_use_has_the_page(mac, monkeypatch):
    app, w = zen()
    other = window("Other", AXDocument="https://example.com/other")
    app.el.has["AXWindows"] = [other, w]
    m, opened = browsers(mac, monkeypatch, app, App(2, "Safari"))
    passing.main("safari", "", "Zen")
    assert opened[0][2] == "https://example.com/a"


def test_a_browser_whose_file_has_another_name(mac, monkeypatch):
    app, _ = zen()
    app.file = "/Applications/Zen Browser.app"
    m, opened = browsers(mac, monkeypatch, app, App(2, "Safari"))
    assert passing.main("safari", "", "Zen") == "Opened the page from Zen in Safari" and len(opened) == 1
    app.active = False
    with pytest.raises(placing.PlacingError, match="Safari shows no web page"):  # not Zen's page into Zen
        passing.main("zen", "", "Zen")


# ---------------------------------------------------------------- picture in picture


def test_only_the_small_window_of_the_browser_that_is_named(mac, monkeypatch):
    x = El(AXRole="AXButton", AXSubrole="AXCloseButton")
    m = mac(App(1, "Safari", active=True), App(2, "Zen"))
    monkeypatch.setattr(floating, "_agent_windows", lambda: [El(AXChildren=[x])])  # that of Safari
    with pytest.raises(placing.PlacingError, match="No video is in picture in picture"):
        floating.main("close", "zen", "Safari")
    assert not pressed(m)
    assert floating.main("close", "safari", "Zen") == floating.main("close", "", "Zen") == "Closed picture in picture"
    assert pressed(m) == [x, x]


def test_what_was_started_for_nothing_is_stopped(mac, monkeypatch):
    button, pressed_by_key = El(AXRole="AXButton", AXTitle="Play"), []
    page = El(AXRole="AXWebArea", AXChildren=[button, El(AXRole="AXVideo", AXSubrole="AXVideo", AXSize=(640, 360))])
    app = App(1, "Safari", active=True)
    mac(app)

    def press(_app, b):
        pressed_by_key.append(b)
        b.has["AXTitle"] = "Pause" if b.has["AXTitle"] == "Play" else "Play"

    monkeypatch.setattr(floating, "_press", press)
    monkeypatch.setattr(floating, "_pip_item", lambda _v: None)  # a player that has no picture in picture
    assert floating._enter(app, El(AXRole="AXWindow", AXChildren=[page]), True) is None
    assert button.has["AXTitle"] == "Play" and len(pressed_by_key) == 2


# ---------------------------------------------------------------- the first step, done while they speak


@pytest.mark.parametrize("rest", ["close", "close this window", "move this window to the left", "summarize this page"])
def test_nothing_is_opened_over_this_window(rest):
    """Notes came to the front, and "this window" was then that of Notes."""
    text = f"Open Notes and {rest}"
    assert leading.first_step(text, "Safari") is None
    if "this" in rest:  # opened before "this" was heard
        assert leading.what_is_left(text, "Open Notes", "Notes", "Safari") == text


def test_other_first_steps_are_as_before():
    assert leading.first_step("Open YouTube, then look up cats", "Safari") == ("Open YouTube", "https://www.youtube.com", "look up cats")
    assert leading.first_step("Open Notes and write a list", "Safari") == ("Open Notes", "Notes", "write a list")


# ---------------------------------------------------------------- a page and a place


def test_who_does_a_page_and_a_place(monkeypatch):
    ran = []
    monkeypatch.setattr(placing.subprocess, "run", lambda args, **_k: ran.append(args[2:]) or SimpleNamespace(stdout='{"ok": true, "say": "Done"}'))
    placing.change("page left zen", "Safari")
    placing.change("page left zen from safari", "Zen")
    placing.change("page left zen", "Zen")  # it is there already: only its window goes
    assert ran == [["qwenfall.passing", "zen", "", "Safari", "left"], ["qwenfall.passing", "zen", "safari", "Zen", "left"], ["qwenfall.placing", "window", "left", "zen", "Zen"]]


def safari_and(mac, monkeypatch, shows):
    page = window("Page", AXDocument="https://example.com/a")
    old, new = window("Old", AXDocument="https://example.com/old"), window("New", AXDocument=shows)
    target = App(2, "Zen", AXFocusedWindow=new, AXWindows=[old, new])
    m, opened = browsers(mac, monkeypatch, App(1, "Safari", active=True, AXFocusedWindow=page, AXWindows=[page]), target)
    said = passing.main("zen", "", "Safari", "left")
    assert len(opened) == 1 and page.has["AXPosition"] == old.has["AXPosition"] == (100, 100)
    return said, new


def test_the_window_with_the_page_goes_to_its_place(mac, monkeypatch):
    said, new = safari_and(mac, monkeypatch, "https://example.com/a/")
    assert said == "Opened the page from Safari in Zen and moved it to the left half of the screen"
    assert (new.has["AXPosition"], new.has["AXSize"]) == ((0, 0), (800, 1000))


def test_a_window_without_the_page_stays(mac, monkeypatch):
    said, new = safari_and(mac, monkeypatch, "https://example.com/other")
    assert said.endswith("did not show the page in time to be moved") and new.has["AXPosition"] == (100, 100)


# ---------------------------------------------------------------- the Dock


def test_a_named_app_comes_back_from_the_dock(mac):
    w = window("Down", AXMinimized=True)
    mac(App(1, "Notes", AXWindows=[w]), App(2, "Safari", active=True))
    assert placing.main("window", "left", "notes", "Safari") == "Moved Notes to the left half of the screen"
    assert w.has["AXMinimized"] is False and w.has["AXSize"] == (800, 1000)


@pytest.mark.parametrize("name, fixed", [("", ()), ("notes", ("AXMinimized",))])
def test_else_it_says_where_the_window_is(mac, name, fixed):
    """ "This window" is none that is in the Dock; and one that does not come back is not moved."""
    w = window("Down", AXMinimized=True, fixed=fixed)
    mac(App(1, "Notes", active=True, AXWindows=[w]))
    with pytest.raises(placing.PlacingError, match="is in the Dock"):
        placing.main("window", "left", name, "Notes")
    assert w.has["AXMinimized"] and w.has["AXPosition"] == (100, 100)


# ---------------------------------------------------------------- numbered tabs


def test_a_numbered_tab_is_a_harmless_key(monkeypatch):
    as_brain_host(monkeypatch, "macos")
    gate = SafetyGate(platform="macos")
    risky = lambda line: gate.needs_risk_check(parse_line(line))  # noqa: E731
    assert not any(risky(f"press cmd+{n}") for n in range(1, 9))
    assert risky("press cmd+shift+3") and risky("press cmd+d")
