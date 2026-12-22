""" "Open this link in Helium" (passing.py): on 22 December the model clicked through Helium's welcome pages for it."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from qwenfall import files, instant, passing, placing
from qwenfall.wordings import without_ums
from routes import route
from test_server import client, send, until

# By a local model (gemma4:26b, some by qwen3.5:4b): "to" is where the page goes; without it, something else is asked.
WORDINGS = [json.loads(line) for line in (Path(__file__).parent / "data" / "pass_wordings.jsonl").read_text().splitlines()]


def test_the_wordings_of_a_local_model():
    wrong = []
    for w in WORDINGS:
        got = route(without_ums(w["said"]), app=w["front"])
        to, _, source = (got[2] if got and got[:2] == ("instant", "pass") else "").replace("google ", "").partition(" from ")
        if to != w.get("to", "") or source and source != w.get("from", source):
            wrong.append((w["said"], got))
    assert len(WORDINGS) > 2000 and not wrong


@pytest.mark.parametrize(
    "said, front, want",
    [
        ("do not open this in Helium", "Safari", None),
        ("open this page in Helium and Chrome", "Safari", None),
        ("open this in Helium and open Safari", "Safari", None),
        ("this page is already open in Helium", "Safari", None),
        ("read this page in Safari", "Safari", None),  # it is there
        ("open this link in Helium", "Messages", None),  # one in a message
        ("open this page in Helium", "Notes", "helium"),
        ("switch to the Helium window", "Safari", None),
        ("open this in Helium, it is in Safari", "Safari", "helium from safari"),
        ("take this page from Safari and open it in Helium", "Safari", "helium from safari"),
        ("switch this to Brave for me", "Safari", "brave"),  # had been a browser called "brave for me"
    ],
)
def test_the_sentence_is_read(said, front, want):
    assert passing.asked(said, instant.is_browser, front) == want


def test_no_file_is_moved_for_it():
    assert files.file_request("Move the current site from Helium to Firefox.", "Helium") is None


@pytest.mark.parametrize(
    "said, want",
    [
        ("Open this link in helium.", "helium"),
        ("open this page in Helium", "helium"),
        ("Open this in Helium", "helium"),
        ("open it in helium", "helium"),
        ("Can you open this tab in Helium please?", "helium"),
        ("Um, open this, like, web page in Helium right now", "helium"),
        ("open this page I'm on in Helium", "helium"),
        ("open up this website in the Helium browser", "helium"),
        ("open this link in a new tab in Helium", "helium"),
        ("open this page over in Helium instead", "helium"),
        ("move this page to helium", "helium"),
        ("move this Safari tab over to Helium", "helium from safari"),
        ("move the page to Helium", "helium"),
        ("send this link to Helium", "helium"),
        ("switch this page to Chrome", "chrome"),
        ("open my current tab in Google Chrome", "google chrome"),
        ("open what I'm looking at in Helium", "helium"),
        ("open Helium with this link", "helium"),
        ("transfer this webpage from Safari to Helium", "helium from safari"),
        ("transfer this page to Helium from Safari", "helium from safari"),
        ("open this Helium page in Safari", "safari from helium"),
    ],
)
def test_what_is_asked(said, want):
    assert files.file_request(said, "Safari") is None
    assert instant.match(said, platform="macos", app="Safari") == instant.Intent("pass", text=want)


@pytest.mark.parametrize(
    "said",
    [
        "open this link in a new tab", "open this link", "open this tab in a new window", "put this link in Notes",
        "send this link to Anna", "send this page to Anna in Messages", "open the first link in Helium", "open the link in the second email in Helium", "open this Wikipedia link in Helium", "open Helium",
        "open YouTube in Helium", "open this link in Helium and summarize it", "copy this into my notes", "go to the next tab",
        "move this window to the left side of my screen", "open this folder in Finder", "what is this page in Safari about",
        "close this tab in Helium", "move this page from Helium to Helium", "type this in Helium",
    ],
)  # fmt: skip
def test_what_is_not(said):
    got = instant.match(said, platform="macos", app="Safari")
    assert got is None or got.kind != "pass"


def test_only_on_a_mac():
    got = instant.match("open this page in Chrome", platform="windows", app="Edge")
    assert got is None or got.kind != "pass"


def test_which_browser():
    apps = "/Applications/"
    has = [("Google Chrome Canary", apps + "Google Chrome Canary.app"), ("Google Chrome", apps + "Google Chrome.app"),
           ("Helium", "/Volumes/Helium/Helium.app"), ("Helium", apps + "Helium.app"), ("Microsoft Edge", "/x/Microsoft Edge.app"), ("Arc", apps + "Arc.app")]  # fmt: skip
    assert passing.pick("chrome", has)[0] == "Google Chrome"
    assert passing.pick("helium", has)[1] == apps + "Helium.app"  # not the disk image it came on
    assert passing.pick("edge", has)[0] == "Microsoft Edge"
    assert passing.pick("firefox", has) is None


def test_which_addresses():
    assert passing.page_url("https://example.com/a?b=c#d") == "https://example.com/a?b=c#d"
    for no in (None, "", "about:blank", "favorites://", "chrome://newtab/", "javascript:alert(1)", "-a Terminal"):
        assert passing.page_url(no) is None


def test_the_process_that_does_it(monkeypatch):
    ran, says = [], [{"ok": True, "say": "Opened the page from Safari in Helium"}]

    def run(args, **_kw):
        ran.append(args[1:])
        return SimpleNamespace(stdout=json.dumps(says[-1]) if says[-1] else "", returncode=0)

    monkeypatch.setattr(passing.subprocess, "run", run)
    assert passing.change("helium", "Safari").startswith("Opened") and ran[-1] == ["-m", "qwenfall.passing", "helium", "", "Safari"]
    passing.change("google chrome from safari", "Helium")
    assert ran[-1][2:] == ["google chrome", "safari", "Helium"]
    for bad, words in (({"ok": False, "say": "Safari is not open."}, "Safari is not open"), (None, "could not be opened")):
        says.append(bad)
        with pytest.raises(placing.PlacingError, match=words):
            passing.change("helium")


@pytest.mark.parametrize("mode, opens", [("drive", True), ("dry-run", False)])
def test_in_a_session(monkeypatch, mode, opens):
    did = []
    monkeypatch.setattr("qwenfall.server.session.sys.platform", "darwin")
    monkeypatch.setattr(passing, "change", lambda want, front="": did.append(want) or "Opened the page from Safari in Helium")

    async def go():
        async with client(mode, platform="macos", drive_consent=True) as (ws, s):
            await send(ws, "input.text.append", text="Open this link in helium.")
            done = await until(ws, "task.updated", state="done")
            await asyncio.wait_for(s.job, 3)
            return done["summary"]

    assert asyncio.run(go()) == ("Opened the page from Safari in Helium" if opens else "Dry run, no page was opened")
    assert did == (["helium"] if opens else [])
