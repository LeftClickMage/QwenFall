"""27 December, the owner: "reports, summaries, and anything typed up should use Word, and if the user doesn't have word, use
Docs. if the user doesn't have docs, then finally use notes". The browser, the clipboard, Notes and Word here are stand-ins."""

import asyncio
import json
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest
from test_research_paper_dec26 import SUBJECT, Model, pages

from tantis import fronting
from tantis.act.executor import ExecResult
from tantis.brain import destination as dest
from tantis.brain import products as ps
from tantis.brain import research_paper as rp
from tantis.commands import parse_line

DOC = "https://docs.google.com/document/d/1AbcDefGhiJklMnoPqrStuVwxYz0123456789/edit?tab=t.0"
OLD = "https://docs.google.com/document/d/0TheUsersOwnDiaryOfManyYears000000000000000/edit"
SIGN_IN = "https://accounts.google.com/v3/signin/identifier?continue=x"
PAPER = rp.Paper("Moss Lamps & Us", "A lamp.", [rp.Section("Light", ["It glows [1]."])], [rp.Reference(1, "Lamps", "site.example", "https://site.example/lamp")])


class Board:
    """The clipboard."""

    def __init__(self, log):
        self.log, self.holds, self.broken = log, "what the user copied", False

    def save(self):
        return self.holds

    def put(self, page):
        if self.broken:
            raise OSError("no")
        self.holds = page
        return 1

    def restore(self, saved, mine):
        self.holds = saved
        self.log.append("restored")


class Browser:
    """A brain with a browser in front of it. `goes`: what the address is, read after read, once docs.new is open."""

    def __init__(self, goes=(DOC,), name="Zen", front=None, before="https://site.example/lamp", paste_error="", on_paste=None, on_read=None):
        self.name, self.front, self.url, self.goes = name, front or name, before, list(goes)
        self.paste_error, self.on_paste, self.on_read = paste_error, on_paste, on_read
        self.cfg = SimpleNamespace(dry_run=False, guide=False)
        s = SimpleNamespace(mode="drive", target_app=None, local=False, acted=[], clock=SimpleNamespace(now=lambda: 100.0))
        self.executor = SimpleNamespace(s=s, execute=self._send)
        self.sent, self.pasted, self.timings, self.opened, self.freed, self.log = [], [], [], False, 0, []
        self.task, self._direct, self.told = "the task", False, []
        self.board = Board(self.log)

    def frontmost_app(self):
        return self.front

    async def page_address(self):
        if self.opened and self.goes:
            self.url = self.goes.pop(0) if len(self.goes) > 1 else self.goes[0]
            if self.on_read:
                self.on_read(self)
        return self.url

    async def _send(self, cmd, frame):
        line = cmd.raw
        self.sent.append(line)
        if line.startswith("open "):
            name = cmd.args["text"]
            if name.startswith("http"):
                self.opened = True
            else:
                self.front = name
        if line == "press cmd+v":
            if self.paste_error:
                return ExecResult(cmd, error=self.paste_error)
            self.pasted.append(self.board.holds)
        return ExecResult(cmd)

    async def raw(self, lines, browser=""):
        self.task, self._direct = "Direct commands", True
        for line in lines:
            if line == "press cmd+v" and self.on_paste:
                self.on_paste(self)  # the gate takes its time, and things happen meanwhile
            res = await self.executor.execute(parse_line(line), None)
            self.timings.append(SimpleNamespace(extra={"error": res.error} if res.error else {}))

    async def _hands_off(self):
        self.freed += 1

    async def _does(self, words):
        self.told.append(words)


@pytest.fixture
def mac(monkeypatch, tmp_path):
    """Returns what was run; `mac.apps` and `mac.idle` can be changed."""
    out = SimpleNamespace(ran=[], apps={"notes": "/n"}, idle=9999.0, touched=9999.0, browser="", home=tmp_path, docs=tmp_path / "Documents")
    out.docs.mkdir()

    def run(args, **_):
        out.ran.append(args)
        return SimpleNamespace(returncode=0)

    fake = SimpleNamespace(run=run, TimeoutExpired=subprocess.TimeoutExpired)
    for module in (rp, ps):
        monkeypatch.setattr(module, "subprocess", fake)
        monkeypatch.setattr(module, "Path", SimpleNamespace(home=lambda: tmp_path))
    monkeypatch.setattr(rp, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr(dest, "sys", SimpleNamespace(platform="darwin", stderr=sys.stderr))
    monkeypatch.setattr(dest, "installed", lambda: out.apps)
    monkeypatch.setattr(fronting, "idle_s", lambda: out.idle)
    monkeypatch.setattr(fronting, "touched_s", lambda: out.touched() if callable(out.touched) else out.touched)
    monkeypatch.setattr(dest, "default_browser", lambda: out.browser)
    for name, value in (("SETTLE_S", 0), ("PASTE_S", 0), ("LOAD_S", 0.8), ("SIGNED_OUT_S", 0.1), ("FRONT_S", 0.3), ("PAUSE_S", 0.3), ("WAIT_S", 1.0)):
        monkeypatch.setattr(dest, name, value)
    return out


def word(mac):
    mac.apps = {"notes": "/n", "microsoft word": "/w", "word": "/w", "pages": "/p", "textedit": "/t"}


def put(brain, app="", stopping=lambda: False):
    docs = None
    if brain is not None:
        docs = dest.google_docs(brain)
        if docs is not None:
            docs.clipboard = brain.board
    return asyncio.run(rp.put(app, PAPER, docs, stopping))


def files(mac):
    return sorted(p.name for p in mac.docs.glob("*.docx"))


def notes(mac):
    return [r for r in mac.ran if r[0] == "/usr/bin/osascript"]


def test_word_when_it_is_there(mac):
    word(mac)
    brain = Browser()
    assert put(brain).startswith("The research paper is open in Microsoft Word") and not brain.sent and not notes(mac)


@pytest.mark.parametrize("browser", ["Zen", "Safari", "Google Chrome"])
def test_no_word_and_signed_in_to_google(mac, browser):
    brain = Browser(["https://docs.new/", DOC], browser)
    said = put(brain)
    assert said.startswith("The research paper is in a new Google Docs document in your Google account, and saved in Documents as \u201cMoss Lamps & Us.docx\u201d"), said
    assert brain.sent == ['open "https://docs.new"', "press cmd+v"] and files(mac) == ["Moss Lamps & Us.docx"] and not mac.ran
    [page] = brain.pasted
    assert page.startswith("<h1>Moss Lamps &amp; Us</h1>") and "<h2>Light</h2>" in page
    assert brain.board.holds == "what the user copied" and brain.freed == 1 and (brain.task, brain._direct) == ("the task", False)


def test_the_browser_comes_to_the_front_first(mac):
    brain = Browser(front="Messages")
    docs = dest.GoogleDocs(brain, "Zen")
    docs.clipboard = brain.board
    assert asyncio.run(docs.fill("<div>x</div>", lambda: False)) == ""
    assert brain.sent[0] == 'open "Zen"'


@pytest.mark.parametrize("page", [SIGN_IN, "https://www.google.com/docs/about/", "https://workspace.google.com/products/docs/"])
def test_not_signed_in_goes_to_notes(mac, page):
    brain = Browser([page])
    said = put(brain)
    assert "in a new note" in said and "not signed in to Google in Zen" in said and "Moss Lamps & Us.docx" in said
    assert len(notes(mac)) == 1 and "press cmd+v" not in brain.sent and brain.board.holds == "what the user copied"


def test_a_sign_in_page_that_is_passed_by(mac):
    assert "Google Docs document" in put(Browser([SIGN_IN, DOC]))


@pytest.mark.parametrize("why", ["no browser", "dry run", "private", "background", "no address"])
def test_where_google_docs_cannot_be_tried(mac, why):
    brain = Browser()
    if why == "no browser":
        brain.front = "Messages"
    elif why == "dry run":
        brain.cfg.dry_run = True
    elif why == "private":
        brain.executor.s.target_app = "Safari"
    elif why == "background":
        brain.executor.s.mode = "background"
    else:
        brain.page_address = None
    assert dest.google_docs(brain) is None
    said = put(brain)
    assert said.startswith("The research paper is in a new note") and "Google" not in said and not brain.sent and not files(mac)


@pytest.mark.parametrize(("app", "opened"), [("Word", "com.microsoft.Word"), ("Pages", "com.apple.iWork.Pages"), ("TextEdit", "com.apple.TextEdit")])
def test_a_named_app_wins(mac, app, opened):
    word(mac)
    brain = Browser()
    assert f"open in {app if app != 'Word' else 'Microsoft Word'}" in put(brain, app) and mac.ran[-1][1:3] == ["-b", opened] and not brain.sent


@pytest.mark.parametrize("app", ["Notes", "Apple Notes"])
def test_notes_when_it_is_named(mac, app):
    word(mac)
    brain = Browser()
    assert put(brain, app).startswith("The research paper is in a new note (") and not brain.sent and len(notes(mac)) == 1


def test_google_docs_when_it_is_named(mac):
    word(mac)
    assert put(Browser(), "Google Docs").startswith("The research paper is in a new Google Docs document")


def test_google_docs_named_and_signed_out(mac):
    word(mac)
    said = put(Browser([SIGN_IN]), "Google Docs")
    assert "open in Microsoft Word" in said and "not signed in" in said and files(mac) == ["Moss Lamps & Us.docx"]


def test_a_named_app_that_is_missing_goes_down_the_order(mac):
    said = put(Browser(), "Pages")
    assert "Google Docs document" in said and "Pages is not on this Mac" in said
    said = put(Browser([SIGN_IN]), "Word")
    assert "in a new note" in said and "Word is not on this Mac" in said and "not signed in" in said
    assert put(None, "Google Docs").endswith("I could not use Google Docs here.")
    mac.apps = {"notes": "/n", "microsoft word": "/w", "word": "/w"}
    assert "open in Microsoft Word" in put(Browser(), "Pages")


def test_the_diary_that_was_open_is_never_pasted_into(mac):
    brain = Browser([OLD], before=OLD)  # docs.new did not open: the address stays
    assert "I could not put it into Google Docs" in put(brain) and not brain.pasted


def test_a_mouse_that_only_moves_does_not_count(mac):
    """28 December: "generate a summary on Sony cameras in Google Docs" went to Word, because the mouse had moved."""
    word(mac)
    mac.idle = 0.0
    assert put(Browser(["https://docs.new/", DOC]), "Google Docs").startswith("The research paper is in a new Google Docs document")


def test_the_user_never_stops_typing(mac):
    mac.touched = 0.0
    brain = Browser()
    said = put(brain)
    assert dest.BUSY in said and not brain.sent and "Moss Lamps & Us.docx" in said and len(notes(mac)) == 1
    assert brain.told == ["Waiting until you pause, for Google Docs"]


def test_it_waits_for_a_pause(mac):
    began = time.monotonic()
    mac.touched = lambda: 0.0 if time.monotonic() - began < 0.4 else time.monotonic() - began - 0.4
    brain = Browser()
    assert put(brain).startswith("The research paper is in a new Google Docs document") and len(brain.pasted) == 1
    assert brain.told == ["Waiting until you pause, for Google Docs", "Putting it into Google Docs"]


def test_named_and_not_possible_says_why_first(mac):
    word(mac)
    mac.touched = 0.0
    assert put(Browser(), "Google Docs").startswith(f"{dest.BUSY} The research paper is open in Microsoft Word")


def test_when_macos_does_not_say(mac):
    mac.touched = None
    brain = Browser()
    assert dest.FAILED in put(brain) and not brain.sent


def test_keys_that_tantis_pressed_are_not_the_users(mac):
    mac.touched = 0.1
    brain = Browser()
    brain.executor.s.acted.append((99.9, "press", "press return"))
    assert "Google Docs document" in put(brain)


def test_asked_for_from_another_app(mac):
    """No browser in front: the one that opens links comes to the front."""
    word(mac)
    mac.browser = "Zen"
    brain = Browser(front="Messages")
    assert "new Google Docs document" in put(brain, "Google Docs") and brain.sent == ['open "Zen"', 'open "https://docs.new"', "press cmd+v"]


def click_at(mac):
    """The user clicks now, and not again."""
    at = time.monotonic()
    mac.touched = lambda: time.monotonic() - at


def test_a_click_while_the_page_loads_starts_it_again(mac):
    """The page in front may be the user's own document then: nothing goes into that."""
    clicks = []

    def click(brain):
        if not clicks:
            clicks.append(click_at(mac))
            brain.url = OLD
            brain.goes = [OLD, DOC]  # still there when it looks again; then the new one

    brain = Browser(["https://docs.new/", DOC], on_read=click)
    assert "Google Docs document" in put(brain)
    assert brain.sent.count('open "https://docs.new"') == 2 and len(brain.pasted) == 1 and brain.url == DOC


@pytest.mark.parametrize("change", [
    lambda b: setattr(b, "goes", [OLD]) or setattr(b, "url", OLD),
    lambda b: setattr(b, "goes", ["https://mail.google.com/mail"]),
    lambda b: setattr(b, "front", "Messages"),
])  # fmt: skip
@pytest.mark.parametrize("once", [True, False], ids=["once", "every time"])
def test_the_page_changes_just_before_the_paste(mac, change, once):
    """Never into another page. The new document is opened again by its own address, and not a second new one."""
    turns = []

    def on_paste(b):
        turns.append(1)
        if not once or len(turns) == 1:
            change(b)

    brain = Browser(on_paste=on_paste)
    send = brain.executor.execute

    async def opens(cmd, frame):
        if cmd.raw == f'open "{DOC}"':
            brain.goes = [DOC]
        return await send(cmd, frame)

    brain.executor.execute = opens
    said = put(brain)
    assert brain.sent.count('open "https://docs.new"') == 1 and brain.board.holds == "what the user copied" and brain.executor.execute == opens and files(mac)
    if once:
        assert "Google Docs document" in said and len(brain.pasted) == 1 and brain.sent.count(f'open "{DOC}"') == 1
    else:
        assert dest.CHANGED in said and "in a new note" in said and not brain.pasted and "press cmd+v" not in brain.sent


def test_a_click_that_allows_the_paste(mac):
    brain = Browser(on_paste=lambda b: click_at(mac))
    assert "Google Docs document" in put(brain) and brain.sent == ['open "https://docs.new"', "press cmd+v"]


@pytest.mark.parametrize("how", ["the app refuses the key", "the clipboard fails"])
def test_the_paste_fails(mac, how):
    brain = Browser(paste_error="no acknowledgement" if how.startswith("the app") else "")
    brain.board.broken = how.startswith("the clipboard")
    said = put(brain)
    assert "I could not put it into Google Docs" in said and "Moss Lamps & Us.docx" in said and len(notes(mac)) == 1
    assert brain.board.holds == "what the user copied"


def test_stopped(mac):
    stop = []
    brain = Browser(on_read=lambda b: stop.append(1))
    assert put(brain, stopping=lambda: bool(stop)) == "" and not brain.pasted and files(mac) and not mac.ran


@pytest.mark.skipif(sys.platform != "darwin", reason="a Mac's clipboard")
def test_the_clipboard_is_put_back():
    AppKit = pytest.importorskip("AppKit")
    board = AppKit.NSPasteboard.pasteboardWithUniqueName()  # one of its own, not the user's
    try:
        clip = dest.Clipboard(board)
        board.clearContents()
        board.setString_forType_("mine", "public.utf8-plain-text")
        saved = clip.save()
        mine = clip.put("<h1>Caf\u00e9</h1><div>a &amp; b</div>")
        assert board.stringForType_("public.html").endswith("<div>a &amp; b</div>") and board.stringForType_("public.utf8-plain-text") == "Caf\u00e9\na & b"
        clip.restore(saved, mine)
        assert board.stringForType_("public.utf8-plain-text") == "mine" and board.stringForType_("public.html") is None
        saved, mine = clip.save(), clip.put("<div>x</div>")
        board.clearContents()
        board.setString_forType_("copied since", "public.utf8-plain-text")
        clip.restore(saved, mine)
        assert board.stringForType_("public.utf8-plain-text") == "copied since"
    finally:
        board.releaseGlobally()


# ------------------------------------------------------------------ product lists
GOT = ps.Listing("https://velorawatch.example/all", "All", "", [ps.Product("Tide <1>", 110.0, currency="USD", number="T-1", photo="https://velorawatch.example/1.jpg", picture=b"")])


def listed(brain, app=""):
    docs = dest.google_docs(brain) if brain else None
    if docs:
        docs.clipboard = brain.board
    return asyncio.run(ps.put(app, "Velora Watches", ["A summary."], GOT, "today", docs))


def test_a_product_list(mac, monkeypatch):
    brain = Browser()
    said = listed(brain)
    assert "Google Docs document" in said and files(mac) == ["Velora Watches.docx"]
    [page] = brain.pasted
    assert '<img src="https://velorawatch.example/1.jpg"' not in page  # no photo was got: words only
    monkeypatch.setattr(GOT.products[0], "picture", b"x")
    monkeypatch.setattr(ps, "layout", lambda *_: rp.documents.Doc("Velora Watches"))
    brain = Browser()
    said = listed(brain)
    assert '<img src="https://velorawatch.example/1.jpg" width="120">' in brain.pasted[0] and "Tide &lt;1&gt;" in brain.pasted[0] and "If a photo is missing" in said
    said = listed(Browser([SIGN_IN]))
    assert said.startswith("It is in a new note, in words only, and saved in Documents as \u201cVelora Watches 3.docx\u201d with them") and "not signed in" in said
    note = notes(mac)[-1][3]
    assert "<li>Tide &lt;1&gt;, T-1, $110</li>" in note and "<img" not in note
    word(mac)
    assert listed(Browser()).startswith("It is open in Word") and listed(None, "Pages").startswith("It is open in Pages")
    assert listed(None, "Notes").startswith("It is in a new note")


# ------------------------------------------------------------------ the whole way, through the gate and the app
@pytest.mark.parametrize("changed", [False, True], ids=["pasted", "another page by then"])
def test_from_the_pages_to_google_docs_in_a_session(mac, monkeypatch, changed):
    from brain_host import as_brain_host
    from test_server import ack, client, send

    from tantis.brain.loop import Brain, RunResult
    from tantis.providers.fake import FakeProvider

    as_brain_host(monkeypatch, "macos")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    planner = FakeProvider(script=['done "The planner had it"'])
    planner.brief = True
    monkeypatch.setattr("tantis.server.session.get_provider", lambda *_: planner)

    async def make(cfg, eyes=None):
        return Model() if cfg.solver == rp.SOLVER else None

    monkeypatch.setattr("tantis.server.session.solver.make", make)
    board = Board([])
    monkeypatch.setattr(dest.GoogleDocs, "clipboard", board)
    lines, events, asked = [], [], []

    async def read_pages(self, task):  # stands in for the browser
        self.paper.read, self.paper.docs = pages(), dest.google_docs(self)
        return RunResult("done", summary="Read the pages")

    monkeypatch.setattr(Brain, "run", read_pages)

    async def talk():
        async with client("drive", platform="macos", drive_consent=True, confirmations=False, capabilities=["ax.query", "autopilot"]) as (ws, s):
            s.cfg.provider = "openrouter:test/planner"
            s.release_solver = lambda *_: None
            await send(ws, "client.state", frontmost_app="Safari", held=[])
            await send(ws, "input.text.append", text=f"Generate a research paper on {SUBJECT} in Google Docs")
            async with asyncio.timeout(60):
                while True:
                    event = json.loads(await ws.recv())
                    events.append(event)
                    data = event["data"]
                    if event["type"] == "computer.commands":
                        for c in data["cmds"]:
                            lines.append(c["line"])
                            await ack(ws, c)
                    elif event["type"] == "ax.query":
                        url = DOC if 'open "https://docs.new"' in lines else "https://site.example/lamp"
                        url = OLD if changed and asked else url  # the gate has asked: the user turned to another page meanwhile
                        await send(ws, "ax.result", query_id=data["query_id"], url=url, elements=[])
                    elif event["type"] == "confirm.request":
                        asked.append(1)
                        await send(ws, "confirm.reply", confirm_id=data["confirm_id"], approved=True)
                    elif event["type"] == "task.updated" and data.get("state") in ("done", "failed", "stopped", "cancelled", "error"):
                        return

    asyncio.run(talk())
    told = json.dumps(events, ensure_ascii=False)
    if changed:
        assert lines == ['open "https://docs.new"', f'open "{DOC}"'] and dest.FAILED in told and notes(mac) and events[-1]["data"]["state"] != "failed"
        assert board.holds == "what the user copied" and not [e for e in events if e["type"] == "error"]
        return
    assert lines == ['open "https://docs.new"', "press cmd+v"], (lines, events[-1])
    assert any(e["type"] == "confirm.request" and e["data"].get("autopilot") for e in events)  # asked again for the key
    assert "Putting the paper into Google Docs" in told and "new Google Docs document" in told and board.holds == "what the user copied"
    assert list(mac.docs.glob("*.docx"))
