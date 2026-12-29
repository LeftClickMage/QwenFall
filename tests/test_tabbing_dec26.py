"""26 December: "Open the YouTube tab in Zen" - a click in the corner, and "YouTube tab opened"."""

import asyncio
import sys
import types

import pytest

from tantis import fronting, instant, placing, tabbing
from tantis.server.session import Session


def zen(monkeypatch, names, compact=False, browser="Zen", stuck=False):
    keys = {"zen": 0}
    tabs = [{"AXTitle": n, "AXSelected": i == 0} for i, n in enumerate(names)]
    window = {"AXTitle": names[0] if names else ""}
    app_el = {"AXFrontmost": True}
    AS = types.SimpleNamespace(AXIsProcessTrusted=lambda: True, AXUIElementCreateApplication=lambda p: app_el, AXUIElementSetMessagingTimeout=lambda *a: 0)
    def act(el, what):
        if what == "AXPress" and not stuck:
            for t in tabs:
                t["AXSelected"] = t is el
    AS.AXUIElementPerformAction = act
    monkeypatch.setitem(sys.modules, "ApplicationServices", AS)
    app = types.SimpleNamespace(processIdentifier=lambda: 1, localizedName=lambda: browser)
    def key():
        keys["zen"] += 1
    for n, f in dict(_app=lambda *a:
        app, _get=lambda el, k: el.get(k), _little=lambda w: False, _sidebar_key=key, _window=lambda e: window,
                     _tabs=lambda w, gecko: tabs if not compact or keys["zen"] % 2 else [], _to_front=lambda *a: None,
                     _wait=lambda f, s: f()).items():
        monkeypatch.setattr(tabbing, n, f)
    monkeypatch.setattr(tabbing.time, "sleep", lambda s: None)
    return tabs, keys

T = ["Inbox - Gmail", "How to embed YouTube videos | Some blog", "(3) Transistors Explained - YouTube", "Notes"]

@pytest.mark.parametrize("browser", ["Zen", "Safari"])
@pytest.mark.parametrize("compact", [False, True])
def test_the_tab_comes_up(monkeypatch, browser, compact):
    if browser == "Safari" and compact:
        pytest.skip("Safari lists them")
    tabs, keys = zen(monkeypatch, T, compact, browser)
    assert "Transistors Explained" in tabbing.main("YouTube", browser, "Notes")
    assert [t["AXSelected"] for t in tabs] == [False, False, True, False] and keys["zen"] == (2 if compact else 0)

def test_no_such_tab_is_said(monkeypatch):
    zen(monkeypatch, ["Inbox - Gmail"])
    with pytest.raises(placing.PlacingError, match="no YouTube tab in Zen"):
        tabbing.main("YouTube", "Zen", "")

def test_a_press_without_effect_is_no_success(monkeypatch):
    zen(monkeypatch, T, stuck=True)
    with pytest.raises(placing.PlacingError, match="did not switch"):
        tabbing.main("YouTube", "Zen", "")


def test_a_page_that_only_speaks_of_the_site_is_not_its_tab(monkeypatch):
    zen(monkeypatch, ["How to embed YouTube videos | Some blog", "Notes"])
    with pytest.raises(placing.PlacingError, match="no youtube tab"):
        tabbing.main("youtube", "Zen", "")


@pytest.mark.parametrize("there", [True, False])
def test_the_open_tab_else_a_new_one(monkeypatch, there):
    ran = []

    def change(site, browser, _front):
        ran.append((site, browser))
        if not there:
            raise placing.PlacingError("I see no youtube tab in Zen.")
        return "Opened the tab \u201cFrogs - YouTube\u201d"

    async def nothing(*_a):
        return None

    async def mac(_t, intent):
        ran.append((intent.kind, intent.text))

    async def quick(_t, intent, _decider):
        ran.append((intent.kind, intent.text, intent.browser))

    monkeypatch.setattr(tabbing, "change", change)
    s = types.SimpleNamespace(publish_tasks=nothing, run_by_mac=mac, run_instant=quick, _cancelled_job=nothing)
    intent = instant.match("Open the YouTube tab in Zen.", platform="macos", app="Notes")
    asyncio.run(Session.tab_or_open(s, types.SimpleNamespace(id=1), intent, "Zen", None))
    assert ran == [("youtube", "Zen"), ("tab", "Opened the tab \u201cFrogs - YouTube\u201d") if there else ("open", "https://www.youtube.com", "Zen")]


def test_the_name_in_its_titles():
    assert [fronting.site_name(a) for a in ("https://www.youtube.com", "https://mail.google.com/mail", "https://en.wikipedia.org")] == ["youtube", "gmail", "wikipedia"]
