""" "Move this Safari tab to the left side of my screen" (placing.py): on 22 December the model clicked about for it."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tantis import files, instant, placing
from tantis.wordings import without_ums
from routes import route
from test_server import client, send, until

# By a local model (gemma4:26b): "want" is what is moved and where; without it, something else is asked.
WORDINGS = [json.loads(line) for line in (Path(__file__).parent / "data" / "place_wordings.jsonl").read_text().splitlines()]


def test_the_wordings_of_a_local_model():
    wrong = []
    for w in WORDINGS:
        got = route(without_ums(w["said"]), app="Safari")
        if (got[2] if got and got[:2] == ("instant", "place") else "") != w.get("want", ""):
            wrong.append((w["said"], got))
    assert len(WORDINGS) > 1900 and not wrong


@pytest.mark.parametrize(
    "said, front, want",
    [
        ("don't move this window to the left", "Safari", None),
        ("move this window to the left half of my other monitor", "Safari", None),
        ("put Safari on the left and Notes on the right", "Safari", "pair beside safari | notes"),
        ("move this word to the left side of the screen", "Notes", None),
        ("move the Word window to the left side of the screen", "Notes", "window left word"),
        ("switch to the tab on the left side", "Safari", None),
        ("move my tabs to the left side", "Safari", None),
        ("put the Dock on the left side of the screen", "Safari", None),
        ("move this window to the left edge", "Safari", "window left"),  # not Microsoft Edge
        # The owner, 22 December: only "this window", "the ... window" or an app's name
        ("put this on the left half of my screen", "Notes", None),
        ("move it to the left side of my screen", "Safari", None),
        ("snap this to the left", "Safari", None),
        ("maximize this", "Notes", None),
        ("fill the whole screen with this", "Notes", None),
        ("put Notes on the left half", "Safari", "window left notes"),
        ("maximize Safari", "Notes", "window fill safari"),
        # ... and one that is not open stays so, unless they say "open"
        ("Open Notes and move it to the right side of the screen", "Safari", "open right notes"),
        ("open Notes and move to the right side of the screen", "Safari", "open right notes"),
        ("Open Safari, then put it on the left half", "Notes", "open left safari"),
        ("open my mail and put it on the right side", "Safari", "open right mail"),
        ("Get the mail app open and put it on the left half", "Safari", "open left mail"),
        ("open Notes and maximize it", "Safari", "open fill notes"),
        ("move the open Notes window to the left", "Safari", "window left notes"),
        ("Notes is open, move it to the left half", "Safari", "window left notes"),
        ("open Notes", "Safari", None),
        ("open Notes and type hello", "Safari", None),
        ("open a new Notes window on the right side", "Safari", None),
        ("move Safari to the left and open Notes", "Safari", None),
        ("open Notes and move it to the other monitor", "Safari", None),
        ("move the window right now to the left", "Safari", "window left"),
        ("move Safari to the left", "Notes", "window left safari"),
        ("Maximize the Messages app", "Safari", "window fill messages"),
    ],
)
def test_the_sentence_is_read(said, front, want):
    got = instant.match(said, platform="macos", app=front)
    assert (got.text if got and got.kind == "place" else None) == want


@pytest.mark.parametrize(
    "said, want",
    [
        ("Move this Safari tab to the left side of my screen.", "tab left safari"),
        ("Move this Safari window to the left side of my screen", "window left safari"),
        ("Move the Safari tab (just the tab) to the left side of my screen", "tab left safari"),
        ("move just this tab to the right half of the screen", "tab right"),
        ("Put this tab on the left side", "tab left"),
        ("Can you move this window to the left?", "window left"),
        ("move the window left", "window left"),
        ("Move windows to the left side of my screen", "window left"),
        ("snap this window to the right", "window right"),
        ("Put Safari on the left half of my screen please", "window left safari"),
        ("move Notes to the right side of the screen", "window right notes"),
        ("Um, can you move this window to, like, the right side of my screen", "window right"),
        ("put this window in the top right corner", "window top-right"),
        ("move this window to the bottom half of the screen", "window bottom"),
        ("move my window to the upper left corner of the screen", "window top-left"),
        ("maximize this window", "window fill"),
        ("make this window fill the whole screen", "window fill"),
        ("make the window as big as possible", "window fill"),
        ("maximize Safari", "window fill safari"),
    ],
)
def test_what_is_asked(said, want):
    assert files.file_request(said, "Safari") is None
    assert instant.match(said, platform="macos", app="Safari") == instant.Intent("place", text=want)


@pytest.mark.parametrize(
    "said",
    [
        "move this tab to the left", "go to the left tab", "next tab", "move to the right tab", "put it on the left side",
        "move the essay to the left side of my screen", "move the picture to the left", "move the essay to my Homework folder",
        "solve the question on the left side of my screen", "make the text bigger", "full screen", "scroll to the top",
        "move Safari to the left and open Notes", "close this window", "minimize this window", "turn right", "make it louder",
        "drag the slider to the right", "move this window to the trash", "put the picture on the right side of the page",
    ],
)  # fmt: skip
def test_what_is_not(said):
    got = instant.match(said, platform="macos", app="Safari")
    assert got is None or got.kind != "place"


def test_only_on_a_mac():
    got = instant.match("move this window to the left", platform="windows")
    assert got is None or got.kind != "place"


def test_where_it_goes():
    free = (0, 40, 1801, 1100)  # below the menu bar
    assert placing.rect_in("left", *free) == (0, 40, 900, 1100)
    assert placing.rect_in("bottom-right", *free) == (900, 590, 900, 550)
    assert placing.rect_in("fill", *free) == free
    x, _, w, _ = placing.rect_in("right", -1440, 0, 1440, 900)  # a screen to the left of the first
    assert (x, w) == (-720, 720)


def test_the_process_that_does_it(monkeypatch):
    ran, says = [], [{"ok": True, "say": "Moved Safari to the left half of the screen"}]

    def run(args, **_kw):
        ran.append(args[1:])
        return SimpleNamespace(stdout=json.dumps(says[-1]) if says[-1] else "", returncode=0)

    monkeypatch.setattr(placing.subprocess, "run", run)
    assert placing.change("tab left", "Safari").startswith("Moved Safari") and ran[-1] == ["-m", "tantis.placing", "tab", "left", "", "Safari"]
    placing.change("window right microsoft word", "Safari")
    assert ran[-1][2:] == ["window", "right", "microsoft word", "Safari"]
    for bad, words in (({"ok": False, "say": "Notes is not open."}, "Notes is not open"), (None, "could not be moved")):
        says.append(bad)
        with pytest.raises(placing.PlacingError, match=words):
            placing.change("window left notes")


@pytest.mark.parametrize("mode, moves", [("drive", True), ("dry-run", False)])
def test_in_a_session(monkeypatch, mode, moves):
    did = []
    monkeypatch.setattr("tantis.server.session.sys.platform", "darwin")
    monkeypatch.setattr(placing, "change", lambda want, front="": did.append(want) or "Moved Safari to the left half of the screen")

    async def go():
        async with client(mode, platform="macos", drive_consent=True) as (ws, s):
            await send(ws, "input.text.append", text="Move this window to the left side of my screen.")
            done = await until(ws, "task.updated", state="done")
            await asyncio.wait_for(s.job, 3)
            return done["summary"]

    assert asyncio.run(go()) == ("Moved Safari to the left half of the screen" if moves else "Dry run, nothing was moved")
    assert did == (["window left"] if moves else [])


def test_no_file_is_moved_for_it():
    assert files.file_request("Can you open Finder for me and move it to the right half of the screen?", "Safari") is None


def test_the_apps_of_this_mac(monkeypatch):
    monkeypatch.setattr(placing, "installed", lambda: {"davinci resolve": "/x", "resolve": "/x", "rectangle": "/y", "screenshot": "/z"})
    for said, want in (
        ("move Resolve to the left half", "window left resolve"),
        ("open DaVinci Resolve and move it to the right side", "open right davinci resolve"),
        ("put the rectangle on the left side", None),  # one in a drawing
        ("move the Rectangle window to the left", "window left rectangle"),
        ("move the screenshot to the right side", None),
    ):
        assert instant.to_place(said, "Safari") == want


def test_what_is_not_open_is_opened_only_when_asked(monkeypatch):
    opened = []

    def app(name, front):
        raise placing.PlacingError(f"{name.title()} is not open.")

    monkeypatch.setattr(placing, "_app", app)
    monkeypatch.setattr(placing, "_opened", opened.append)
    monkeypatch.setitem(__import__("sys").modules, "AppKit", SimpleNamespace())
    monkeypatch.setitem(__import__("sys").modules, "ApplicationServices", SimpleNamespace(AXIsProcessTrusted=lambda: True))
    for what, want in (("window", []), ("open", ["notes"])):
        with pytest.raises(placing.PlacingError, match="Notes is not open"):
            placing.main(what, "right", "notes", "Safari")
        assert opened == want
