"""28 December, the owner: "if the bot opens websites to do research, make the bot close the tabs after gathering all the info and
bring the user back to his original page (unless it still needs those tabs open)"."""

import asyncio
import json
import sys
from types import SimpleNamespace

import pytest

from tantis import fronting, placing, untab
from tantis.act.executor import ExecResult
from tantis.commands import parse_line
from tantis.config import Config
from tantis.server import tidying
from tantis.server.dispatch import WireSink
from tantis.server.session import Session

HOME, G = "https://www.garden.example/frogs", "https://www.google.com/search?q=black+holes"
A, B = "https://a.example/holes", "https://b.example/space?id=4"


# ------------------------------------------------------------- a browser, as Accessibility shows it
class Browser:
    """Tabs are [title, address]; the one in front has the number `at`."""

    def __init__(self, monkeypatch, tabs, at=-1, name="Safari", front=True, number=7, compact=False, touched=None):
        self.tabs, self.name, self.front, self.compact = [dict(AXTitle=t, url=u) for t, u in tabs], name, front, compact
        self.at, self.keys, self.slid, self.raised, self.asks, self.number = at % len(tabs), 0, 0, [], False, number
        self.window, self.el = {"AXTitle": "x"}, {}
        item = {"AXMenuItemCmdChar": "W", "AXMenuItemCmdModifiers": 0, "AXEnabled": True}
        other = {"AXMenuItemCmdChar": "W", "AXMenuItemCmdModifiers": 1, "AXEnabled": True}
        bar = {"AXChildren": [{}, {}, {"AXChildren": [{"AXChildren": [other, item]}]}]}

        def get(el, key):
            if el is self.el:
                return {"AXFrontmost": self.front, "AXWindows": [self.window] if self.tabs else [], "AXMenuBar": bar}.get(key)
            return el.get(key) if el else None

        def act(el, _what):
            if el is item:
                self.close()
            else:
                self.at = next(i for i, t in enumerate(self.tabs) if t is el)

        def key(code, _flags):
            assert code == 13 and self.front
            self.keys += 1
            self.close()

        def sidebar():
            self.slid += 1

        AS = SimpleNamespace(AXIsProcessTrusted=lambda: True, AXUIElementCreateApplication=lambda p: self.el, AXUIElementSetMessagingTimeout=lambda *a: 0, AXUIElementPerformAction=act)
        monkeypatch.setitem(sys.modules, "ApplicationServices", AS)
        monkeypatch.setitem(sys.modules, "Quartz", SimpleNamespace(kCGEventFlagMaskCommand=1))
        app = SimpleNamespace(processIdentifier=lambda: 1, localizedName=lambda: name)
        listed = lambda w: self.tabs if len(self.tabs) > 1 and (not compact or self.slid % 2) else []  # noqa: E731
        for n, f in dict(_app=lambda *a: app, _get=get, _keys=key, _little=lambda w: False, _sidebar_key=sidebar, _every_tab=listed,
                         _window=lambda e: self.window if self.tabs else None, _to_front=self.to_front, _wait=lambda f, s: f(),
                         _shows=lambda w: self.tabs[self.at]["url"] if self.tabs else None).items():  # fmt: skip
            monkeypatch.setattr(untab, n, f)
        monkeypatch.setattr("tantis.tabbing._get", get)
        monkeypatch.setattr(untab.time, "sleep", lambda s: None)
        monkeypatch.setattr(fronting, "touched_s", touched or (lambda: 1e6))
        monkeypatch.setattr(fronting, "windows", lambda: [fronting.Window(number, 1, name, "x", 0, 0, 900, 700)])
        monkeypatch.setattr(fronting, "main", lambda w: self.raised.append(w.app))

    def to_front(self, *_a):
        self.front = True

    def close(self):
        if not self.asks:
            self.tabs.pop(self.at)
            self.at = max(0, self.at - 1)

    @property
    def urls(self):
        return [t["url"] for t in self.tabs]


def job(*pages, before=(7,), address=HOME, title="Frogs", window=None, **more):
    rows = [{"addresses": [u], "title": t} for t, u in pages]
    return {"browser": "Safari", "pages": rows, "windows": list(before), "origin": {"window": window, "address": address, "title": title}, "stay": None, "raise": False, "quiet": False, **more}


OURS = (("black holes - Google Search", G), ("Holes", A), ("Space", B))
USER = [("Mail", "https://mail.example/"), ("Frogs", HOME)]


@pytest.mark.parametrize("name", ["Safari", "Google Chrome", "Zen", "Firefox"])
def test_they_close_and_the_users_page_is_back(monkeypatch, name):
    b = Browser(monkeypatch, [*USER, *OURS], name=name)
    assert untab.main(job(*OURS)) == {"closed": 3, "left": 0}
    assert b.urls == [u for _, u in USER] and b.tabs[b.at]["url"] == HOME
    assert b.keys == (3 if name in ("Zen", "Firefox") else 0)  # the others have it in their menu


def test_zen_in_compact_mode_shows_its_tabs_and_hides_them_again(monkeypatch):
    b = Browser(monkeypatch, [*USER, *OURS], name="Zen", compact=True)
    assert untab.main(job(*OURS))["closed"] == 3 and b.slid == 2 and b.urls == [u for _, u in USER]


def test_back_to_the_tab_also_when_the_browser_picks_another_one(monkeypatch):
    b = Browser(monkeypatch, [("Frogs", HOME), ("Mail", "https://mail.example/"), *OURS])
    assert untab.main(job(*OURS))["closed"] == 3 and b.tabs[b.at]["url"] == HOME


def test_one_of_them_behind_a_tab_of_the_user_is_found_by_its_name(monkeypatch):
    b = Browser(monkeypatch, [("Frogs", HOME), OURS[0], ("Mail", "https://mail.example/"), OURS[1]])
    assert untab.main(job(*OURS[:2])) == {"closed": 2, "left": 0} and b.urls == [HOME, "https://mail.example/"]


def test_the_user_went_to_another_tab(monkeypatch):
    for at in (0, 2):  # their own, or an earlier one of ours, which they read
        b = Browser(monkeypatch, [*USER, *OURS], at=at)
        assert untab.main(job(*OURS)) == {"closed": 0, "left": 3} and b.at == at


def test_the_user_went_on_from_the_page(monkeypatch):
    b = Browser(monkeypatch, [*USER, *OURS[:2], ("More", "https://b.example/space?id=5")])
    assert untab.main(job(*OURS)) == {"closed": 0, "left": 2} and len(b.tabs) == 5


def test_a_click_meanwhile_ends_it(monkeypatch):
    b = Browser(monkeypatch, [*USER, *OURS], touched=lambda: -1)
    assert untab.main(job(*OURS))["closed"] == 0 and len(b.tabs) == 5


def test_a_page_that_the_user_has_open_twice_is_not_picked_by_its_name(monkeypatch):
    b = Browser(monkeypatch, [("Holes", "https://a.example/other"), ("Holes", A), ("Frogs", HOME), OURS[2]])
    assert untab.main(job(OURS[1], OURS[2])) == {"closed": 1, "left": 1} and A in b.urls


def test_the_last_tab_of_the_users_window_stays(monkeypatch):
    b = Browser(monkeypatch, [OURS[0]])
    assert untab.main(job(OURS[0], address="", title="")) == {"closed": 0, "left": 1} and b.urls == [G]


def test_a_window_that_came_with_the_page_goes_with_it(monkeypatch):
    b = Browser(monkeypatch, [OURS[0]], number=9)
    assert untab.main(job(OURS[0], address="", title="")) == {"closed": 1, "left": 0} and not b.tabs


def test_a_page_that_does_not_let_go_ends_it(monkeypatch):
    b = Browser(monkeypatch, [*USER, *OURS])
    b.asks = True  # "Leave this page?"
    assert untab.main(job(*OURS)) == {"closed": 0, "left": 3}


def test_another_app_in_front(monkeypatch):
    b = Browser(monkeypatch, [*USER, *OURS], front=False)
    assert untab.main(job(*OURS))["closed"] == 0 and not b.front
    note = dict(id=3, pid=2, app="Notes", title="Holes", x=0, y=0, w=500, h=500)
    assert untab.main(job(*OURS, stay=note, **{"raise": True}))["closed"] == 3
    assert b.raised == ["Notes"]  # the note that it went into is in front again


def test_back_to_the_app_the_user_was_in(monkeypatch):
    b = Browser(monkeypatch, [*USER, *OURS])
    untab.main(job(*OURS, address="", window=dict(id=3, pid=2, app="Mail", title="Inbox", x=0, y=0, w=500, h=500)))
    assert b.raised == ["Mail"]


@pytest.mark.parametrize("name, closed", [("Safari", 3), ("Zen", 0)])
def test_after_a_stop_no_key_is_pressed(monkeypatch, name, closed):
    b = Browser(monkeypatch, [*USER, *OURS], name=name)
    window = dict(id=3, pid=2, app="Mail", title="Inbox", x=0, y=0, w=500, h=500)
    assert untab.main(job(*OURS, quiet=True, window=window))["closed"] == closed and b.keys == b.slid == 0 and not b.raised


@pytest.mark.parametrize("a, b, same", [
    ("http://a.example/x/", "https://www.a.example/x?utm_source=g&gclid=1", True), (G, G + "&sei=abc&ei=1", True), (A, A + "#part", True),
    (G, "https://www.google.com/search?q=white+holes", False), (B, "https://b.example/space?id=5", False), (A, "https://a.example/", False), ("", "", False),
])  # fmt: skip
def test_the_same_page(a, b, same):
    assert untab.same_page(a, b) is same


# ------------------------------------------------------------- which requests
@pytest.mark.parametrize("said, kind", [
    ("Research black holes", "close"), ("Use websites to research black holes and write a note", "close"),
    ("Look up black holes and tell me how big they are", "close"), ("Look up the best places in New Jersey and put a summary in a new note", "close"),
    ("Look up cheap flights to Miami and tell me the best one", "keep"), ("Research black holes and leave the tabs open", "keep"),
    ("look up penguins", ""), ("search for penguins", ""), ("open wikipedia and tell me who made the first clock", ""),
    ("find an article about black holes", ""), ("play the newest video by Skeppy", ""), ("open a few websites about black holes", ""),
])  # fmt: skip
def test_what_becomes_of_the_tabs(said, kind):
    assert tidying.tabs_after(said) == kind


def test_papers_and_products():
    assert tidying.tabs_after("write a research paper on jazz", paper=True) == "close"
    assert tidying.tabs_after("the ProMaster watches in Word", products=True, document=True) == "close"
    assert tidying.tabs_after("list the ProMaster watches", products=True) == "keep"


# ------------------------------------------------------------- in the session
def session(monkeypatch, windows=None):
    s = Session(Config(decider="fake"), ws=object())
    s.mode, s.platform, s.capabilities, s.target_app = "drive", "macos", {"ax.query"}, ""
    events, s.at = [], HOME
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(tidying, "typed_s", lambda: 1e6)
    s.windows_open = lambda: list(windows or [fronting.Window(7, 1, "Safari", "Frogs", 0, 0, 900, 700)])

    async def request(key, kind, timeout, **data):
        return {"url": s.at}

    async def emit(kind, **data):
        events.append((kind, data))

    s.request, s.emit, s.events = request, emit, events
    return s


def brain(**more):
    return SimpleNamespace(cfg=SimpleNamespace(guide=False, dry_run=False), **more)


async def opens(s, *addresses, error=None):
    sink = WireSink(s)

    async def sent(cmd, frame):
        return ExecResult(cmd, error=error)

    sink._execute = sent
    for a in addresses:
        await sink.execute(parse_line(f'open "{a}"'), None)
        s.at = a
        await s.page_address()


def jobs(monkeypatch, left=0):
    seen = []

    def change(j):
        seen.append(j)
        return {"closed": len(j["pages"]) - left, "left": left}

    monkeypatch.setattr(untab, "change", change)
    return seen


def test_only_what_it_opened_itself_is_on_the_list(monkeypatch):
    seen, s = jobs(monkeypatch), session(monkeypatch)

    async def go():
        s.begin_trail(brain(), "Research black holes")
        await opens(s, G, A, "https://docs.new", "Notes")
        await s.tidy_tabs()
        await s.tidy_tabs()

    asyncio.run(go())
    assert len(seen) == 1 and [p["addresses"] for p in seen[0]["pages"]] == [[G], [A]]
    assert seen[0]["windows"] == [7] and seen[0]["origin"]["address"] == HOME and seen[0]["origin"]["title"] == "Frogs"
    assert s.with_tabs("Saved in a new note") == "Saved in a new note"


def test_what_did_not_open_is_not_on_it(monkeypatch):
    seen, s = jobs(monkeypatch), session(monkeypatch)

    async def go():
        s.begin_trail(brain(), "Research black holes")
        await opens(s, A, error="stale_target")
        await s.tidy_tabs()

    asyncio.run(go())
    assert not seen


def test_the_users_own_page_is_never_one_of_them(monkeypatch):
    seen, s = jobs(monkeypatch), session(monkeypatch)

    async def go():
        s.begin_trail(brain(), "Research frogs")
        await opens(s, HOME, A)
        await s.tidy_tabs()

    asyncio.run(go())
    assert [p["addresses"] for p in seen[0]["pages"]] == [[A]] and s.tabs_said == "1 tab that I opened for this is still open."


def test_where_a_site_sends_the_browser_on_to(monkeypatch):
    s = session(monkeypatch)
    s.trail = tidying.Trail("close", address=HOME)
    s.page_opened(A, "Safari")
    for seen in (HOME, "https://a.example/en/holes", "https://bank.example/", "https://a.example/login"):
        s.page_seen(seen)
    assert s.trail.pages[0].addresses == [A, "https://a.example/en/holes"]
    s.page_opened(G, "Safari")
    s.page_seen(B)
    assert s.trail.pages[1].addresses == [G]  # not without a click of ours
    s.acted.append((s.clock.now(), "click", "click 5 5"))
    s.page_seen(B)
    assert s.trail.pages[1].addresses == [G, B]


def test_a_page_that_the_user_types_in_stays(monkeypatch):
    seen, s = jobs(monkeypatch), session(monkeypatch)

    async def go():
        s.begin_trail(brain(), "Research black holes")
        await opens(s, G, A)
        s.trail.pages[-1].at -= 9
        monkeypatch.setattr(tidying, "typed_s", lambda: 1.0)
        await s.tidy_tabs()

    asyncio.run(go())
    assert not seen and s.with_tabs("Done") == "Done. 2 tabs that I opened for this are still open."


def test_tabs_that_are_still_needed_are_said(monkeypatch):
    seen, s = jobs(monkeypatch), session(monkeypatch)

    async def go():
        s.begin_trail(brain(), "Look up cheap flights to Miami and tell me the best one")
        await opens(s, G, A)
        await s.tidy_tabs()

    asyncio.run(go())
    assert not seen and s.tabs_said == "I left 2 tabs open in case you still need them."
    assert len(s.with_tabs("word " * 60)) <= tidying.SHOWN


@pytest.mark.parametrize("change", [dict(mode="background"), dict(target_app="Notes"), dict(platform="windows"), dict(capabilities=set())])
def test_not_where_it_has_no_business(monkeypatch, change):
    s = session(monkeypatch)
    for k, v in change.items():
        setattr(s, k, v)
    s.begin_trail(brain(), "Research black holes")
    assert s.trail is None


@pytest.mark.parametrize("failed", ["", "I ran out of time"])
def test_after_a_stop_or_a_failure(monkeypatch, failed):
    seen, s = jobs(monkeypatch, left=1), session(monkeypatch)

    async def go():
        s.begin_trail(brain(), "Research black holes")
        await opens(s, G, A)
        s.tidy_later(failed)
        await s.tidying

    asyncio.run(go())
    assert seen[0]["quiet"] is (not failed)
    said = [d["text"] for k, d in s.events if k == "say"]
    assert said == (["I ran out of time. 1 tab that I opened for this is still open."] if failed else [])


def test_not_once_the_next_task_runs(monkeypatch):
    seen, s = jobs(monkeypatch), session(monkeypatch)

    async def go():
        s.begin_trail(brain(), "Research black holes")
        await opens(s, G)
        s.tidy_later()
        s.current = 5
        await s.tidying

    asyncio.run(go())
    assert not seen and s.trail is None


# ------------------------------------------------------------- a whole task, over the wire
@pytest.mark.parametrize("status, left, says", [
    ("done", 0, []), ("done", 1, ["They are dense.\n\n1 tab that I opened for this is still open."]), ("asked", 0, []), ("max_turns", 0, []),
])  # fmt: skip
def test_a_whole_task(monkeypatch, status, left, says):
    import brain_host
    from test_server import client, send

    from tantis.brain.loop import RunResult
    from tantis.providers.fake import FakeProvider
    from tantis.server.dispatch import SessionBrain

    brain_host.as_brain_host(monkeypatch, "macos")
    seen, order = jobs(monkeypatch, left), []
    change = untab.change
    monkeypatch.setattr(untab, "change", lambda j: order.append("closed") or change(j))
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(tidying, "typed_s", lambda: 1e6)
    monkeypatch.setattr(FakeProvider, "brief", False, raising=False)
    monkeypatch.setattr(Session, "scripted_ok", lambda self, mode: True)
    monkeypatch.setattr(Session, "windows_open", lambda self: [fronting.Window(7, 1, "Safari", "Frogs", 0, 0, 900, 700)])

    async def sent(self, cmd, frame):
        return ExecResult(cmd)

    async def address(self):
        return HOME

    async def run(self, task):
        for a in (G, A):
            await self.executor.execute(parse_line(f'open "{a}"'), None)
        order.append("answered")
        self.answer = "They are dense." if status == "done" else ""
        self._answered = bool(self.answer)
        return RunResult(status, "answered")

    monkeypatch.setattr(WireSink, "_execute", sent)
    monkeypatch.setattr(Session, "page_address", address)
    monkeypatch.setattr(SessionBrain, "run", run)

    async def go():
        async with client("drive", platform="macos", drive_consent=True, capabilities=["ax.query"]) as (ws, s):
            await send(ws, "input.text.append", text="Look up black holes and tell me how dense they are")
            got = []
            async with asyncio.timeout(10):
                while not (got and got[-1][0] == "computer.label.updated" and got[-1][1]["label"] == "Listening"):
                    e = json.loads(await ws.recv())
                    got.append((e["type"], e["data"]))
            if s.tidying:
                await s.tidying
            return got

    got = asyncio.run(go())
    assert [d["text"] for t, d in got if t == "say"] == says
    assert next((d.get("summary") for t, d in got if t == "task.updated" and d["state"] == "done" and d.get("summary")), None) is None
    assert order == (["answered"] if status == "asked" else ["answered", "closed"]) and len(seen) == (status != "asked")


def test_pinned_tabs_are_a_group_of_their_own(monkeypatch):
    """28 December, live in Zen: 9 pinned tabs and 32 others. Only the first group was counted, so a closed tab did not count."""
    tab = lambda name: {"AXSubrole": "AXTabButton", "AXTitle": name}  # noqa: E731
    page = {"AXRole": "AXWebArea", "AXChildren": [tab("a tab drawn by the page")]}
    bar = {"AXRole": "AXTabGroup", "AXChildren": [{"AXRole": "AXGroup", "AXChildren": [tab("Mail"), tab("News")]}, {"AXRole": "AXGroup", "AXChildren": [tab("One"), tab("Two"), tab("Three")]}]}
    window = {"AXRole": "AXWindow", "AXChildren": [page, {"AXRole": "AXToolbar", "AXChildren": [bar]}]}
    monkeypatch.setattr(placing, "_get", lambda el, what: el.get(what))
    assert [t["AXTitle"] for t in untab._every_tab(window)] == ["Mail", "News", "One", "Two", "Three"]
