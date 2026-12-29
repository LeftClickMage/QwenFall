"""28 December, live in Zen: 9 pinned tabs in a group of their own, 32 others in the next one, and only the first group was
read. A tab was not found by its name, nor the one that plays, and a tab was not moved. Windows and tabs here are made up."""

import pytest

from tantis import placing, playing, tabbing
from tantis.playing import Now
from test_windows_and_pages_dec23b import App, El, mac, window  # noqa: F401  (mac is a fixture)

PINNED = ["Inbox - Gmail", "Calendar"]
OTHERS = ["News", "Frogs of the Amazon | Part 1 - YouTube", "Notes"]
FOLDER = ["Lilies - Wikipedia"]
FROGS = Now("Zen", "com.example.1", "Frogs of the Amazon | Part 1", "Nora Films", True)


def tab(name, front):
    return El(AXRole="AXRadioButton", AXSubrole="AXTabButton", AXTitle=name, AXSelected=name == front)


def groups(*named, front=""):
    return [El(AXRole="AXGroup", AXChildren=[tab(n, front) for n in names]) for names in named]


def listed(window):
    """All of them, as made up here: not by the code that is tested."""
    out, todo = [], [window]
    while todo:
        el = todo.pop(0)
        out += [el] if el.has.get("AXSubrole") == "AXTabButton" else []
        todo += [k for k in el.has.get("AXChildren", []) if k.has["AXRole"] != "AXWebArea"]
    return out


def zen(pinned=PINNED, others=OTHERS, folder=FOLDER, front="News"):
    first, second = groups(pinned, others, front=front)
    if folder:
        second.has["AXChildren"][1:1] = groups(folder, front=front)  # between two tabs
    bar = El(AXRole="AXToolbar", AXChildren=[El(AXRole="AXTabGroup", AXChildren=[first, second])])
    page = El(AXRole="AXWebArea", AXChildren=[tab("Drawn by the page - YouTube", "")])
    return window(front, AXDocument="https://example.com/a", AXChildren=[page, bar])


def browser(mac, *windows, name="Zen", compact=False):  # noqa: F811
    """A press selects a tab. In compact mode the row is listed only while the sidebar shows."""
    app = App(1, name, active=True, AXFocusedWindow=windows[0], AXWindows=list(windows))
    m = mac(app)
    m.tabs = {id(w): listed(w) for w in windows}
    for w in windows:
        m.on[w, "AXRaise"] = lambda w=w: app.el.has.update(AXFocusedWindow=w)
        for t in m.tabs[id(w)]:
            m.on[t, "AXPress"] = lambda t=t, w=w: [other.has.update(AXSelected=other is t) for other in m.tabs[id(w)]]
    if compact:
        bars = {id(w): w.has["AXChildren"] for w in windows}
        for w in windows:
            w.has["AXChildren"] = bars[id(w)][:1]

        def key(*_a):
            m.keys.append(1)
            w = app.el.has["AXFocusedWindow"]
            w.has["AXChildren"] = bars[id(w)] if len(w.has["AXChildren"]) == 1 else bars[id(w)][:1]

        m.sidebar = key
    return app, m


def in_front(m, w):
    return [t.has["AXTitle"] for t in m.tabs[id(w)] if t.has["AXSelected"]]


def test_all_of_them_and_in_their_order(mac):  # noqa: F811
    w = zen()
    browser(mac, w)
    names = [t.has["AXTitle"] for t in placing._tabs(w, True)]
    assert names == [*PINNED, OTHERS[0], *FOLDER, *OTHERS[1:]]  # none that the page draws


@pytest.mark.parametrize("name", ["Zen", "Firefox"])
@pytest.mark.parametrize("compact", [False, True])
@pytest.mark.parametrize(("wanted", "title"), [("YouTube", OTHERS[1]), ("Wikipedia", FOLDER[0]), ("Gmail", PINNED[0])])
def test_by_its_name_in_every_group(mac, monkeypatch, name, compact, wanted, title):  # noqa: F811
    w = zen()
    _, m = browser(mac, w, name=name, compact=compact)
    if compact:
        monkeypatch.setattr(tabbing, "_sidebar_key", m.sidebar)
    assert tabbing.main(wanted, name, "Notes") == f"Opened the tab \u201c{title}\u201d"
    assert in_front(m, w) == [title] and len(m.keys) == (2 if compact else 0)


def test_of_two_the_open_one_else_the_pinned_one(mac):  # noqa: F811
    for front, title in (("Cats - YouTube", "Cats - YouTube"), ("News", "Frogs - YouTube")):
        w = zen(["Frogs - YouTube"], ["News", "Cats - YouTube"], front=front)
        _, m = browser(mac, w)
        tabbing.main("YouTube", "Zen", "")
        assert in_front(m, w) == [title]


@pytest.mark.parametrize("compact", [False, True])
def test_the_one_that_plays_in_every_group_of_every_window(mac, monkeypatch, compact):  # noqa: F811
    one, two = zen(others=["News"], folder=[]), zen()
    app, m = browser(mac, one, two, compact=compact)
    monkeypatch.setattr(playing, "_running", lambda _now: app)
    if compact:
        monkeypatch.setattr(playing, "_sidebar_key", m.sidebar)
    assert playing.show(FROGS) == f"Opened the tab \u201c{OTHERS[1]}\u201d"
    assert in_front(m, two) == [OTHERS[1]] and in_front(m, one) == ["News"] and app.el.has["AXFocusedWindow"] is two
    assert len(m.keys) == (4 if compact else 0)  # each sidebar that came went again


# ---------------------------------------------------------------- a tab to a window of its own


def moves(monkeypatch, app, m):
    """The menu of a tab in Zen: the tab that it was opened for goes to a new window."""
    of = []

    def menu(_el, t):
        of.append(t.has["AXTitle"])
        item, own = El(AXRole="AXMenuItem", AXEnabled=True), window(t.has["AXTitle"])
        m.on[item, "AXPress"] = lambda: app.el.has.update(AXWindows=[own, *app.el.has["AXWindows"]], AXFocusedWindow=own)
        return item

    monkeypatch.setattr(placing, "_tab_menu_item", menu)
    return of


@pytest.mark.parametrize("pinned", [["Calendar"], PINNED])  # one pinned tab was taken for the only one: the whole window went
def test_the_tab_in_front_is_moved_and_not_its_window(mac, monkeypatch, pinned):  # noqa: F811
    w = zen(pinned)
    app, m = browser(mac, w)
    of = moves(monkeypatch, app, m)
    assert placing.main("tab", "left", "", "Zen") == "Moved the Zen tab to the left half of the screen"
    own = app.el.has["AXWindows"][0]
    assert of == ["News"] and own is not w and own.has["AXSize"] == (800, 1000) and w.has["AXPosition"] == (100, 100)


def test_the_only_tab_goes_with_its_window(mac, monkeypatch):  # noqa: F811
    w = zen([], ["News"], [])
    app, m = browser(mac, w)
    of = moves(monkeypatch, app, m)
    placing.main("tab", "left", "", "Zen")
    assert not of and app.el.has["AXWindows"] == [w] and w.has["AXSize"] == (800, 1000)


# ---------------------------------------------------------------- Safari and Chrome stay as they were


@pytest.mark.parametrize("name", ["Safari", "Google Chrome", "Helium"])
def test_other_browsers_have_one_row(mac, name):  # noqa: F811
    """A second list of the same tab, as in a sidebar, does not make two of it: it is the only one, and its window is moved."""
    w = window("News", AXDocument="https://example.com/a", AXChildren=groups(["News"], ["News"], front="News"))
    app, _ = browser(mac, w, name=name)
    assert [t.has["AXTitle"] for t in placing._tabs(w, False)] == ["News"]
    placing.main("tab", "left", "", name)
    assert app.el.has["AXWindows"] == [w] and w.has["AXSize"] == (800, 1000)
