""" "Open Gemini in this window" (here.py): on 22 December the file commands took Safari's window for one of Finder's."""

import asyncio
import json
from pathlib import Path

import pytest

from qwenfall import files, instant
from qwenfall.wordings import without_ums
from brain_host import as_brain_host
from routes import route
from test_server import client, send, until

GEMINI = "https://gemini.google.com"
# By a local model (gemma4:26b): "want" is the site that is opened; without it, something else is asked.
WORDINGS = [json.loads(line) for line in (Path(__file__).parent / "data" / "here_wordings.jsonl").read_text().splitlines()]


def _link(got):
    return got[2].rstrip("/").replace("//www.", "//") if got and got[:2] == ("instant", "open") and got[2].startswith("http") else ""


def test_the_wordings_of_a_local_model():
    wrong = [(w["said"], got) for w in WORDINGS if _link(got := route(without_ums(w["said"]), app="Safari")) != w.get("want", "")]
    assert len(WORDINGS) > 1000 and not wrong


@pytest.mark.parametrize(
    "said, link",
    [
        ("Open Gemini in this window.", GEMINI),  # the three of the owner
        ("Open Gemini.com in this window.", "https://Gemini.com"),
        ("Pull up gemini.google.com in this window.", GEMINI),
        ("open gemini here", GEMINI),
        ("In this window, open YouTube", "https://www.youtube.com"),
        ("open Spotify in this window", "https://open.spotify.com"),  # not the app: "in this window"
        ("go to Gemini in a new tab", GEMINI),
        ("open a new tab and go to Gemini", GEMINI),
        ("search Google for cats in this window", "https://www.google.com/search?q=cats"),
    ],
)
@pytest.mark.parametrize("app", ["Safari", "Helium"])
def test_it_opens_in_the_browser_in_front(said, link, app):
    assert files.file_request(said, app) is None
    assert instant.match(said, platform="macos", app=app) == instant.Intent("open", text=link, browser=app)


def test_with_another_app_in_front():
    assert instant.match("open Gemini in this window", platform="macos", app="Notes") == instant.Intent("open", text=GEMINI)
    assert files.file_request("open Gemini in this window", "Finder")  # a folder, perhaps
    assert files.file_request("pull up gemini.google.com in this window", "Finder") is None
    assert files.file_request("open the Homework folder in this window", "Finder")
    assert files.file_request("open the essay in this window", "Safari") is None


@pytest.mark.parametrize(
    "said",
    [
        "open Gemini in this tab", "open Gemini in a new window", "open Gemini in a private window", "don't open Gemini in this window",
        "close Gemini in this window", "is Gemini open in this window", "open Gemini and YouTube in this window", "how do I open Gemini here",
        "open Gemini in this window and ask it what a derivative is", "open the first video in this window", "open a new tab in this window",
    ],
)  # fmt: skip
def test_what_is_not(said):
    got = instant.match(said, platform="macos", app="Safari")
    assert got is None or not got.browser
    assert not _link(route(said, app="Safari"))


def test_the_app_is_told_which_browser(monkeypatch):
    as_brain_host(monkeypatch, "macos")

    async def go():
        async with client("drive", platform="macos", drive_consent=True) as (ws, s):
            s.state["frontmost_app"] = "Helium"
            await send(ws, "input.text.append", text="Open Gemini in this window.")
            got = await until(ws, "computer.commands")
            return got["cmds"][0]

    cmd = asyncio.run(go())
    assert cmd["line"] == f'open "{GEMINI}"' and cmd["browser"] == "Helium"
