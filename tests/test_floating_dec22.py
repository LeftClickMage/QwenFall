"""Picture in picture (floating.py): the video in the small window that stays on top, by the item in its own menu."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from qwenfall import files, floating, instant, placing
from qwenfall.wordings import without_ums
from routes import route
from test_server import client, send, until

# By a local model (gemma4:26b): "want" is on or off; without it, something else is asked.
WORDINGS = [json.loads(line) for line in (Path(__file__).parent / "data" / "float_wordings.jsonl").read_text().splitlines()]


def test_the_wordings_of_a_local_model():
    wrong = []
    for w in WORDINGS:
        got = route(without_ums(w["said"]), app="Safari")
        what = got[2].split(" in ")[0] if got and got[:2] == ("instant", "float") else None
        if {"play": "on", "on": "on", "back": "off", "close": "off"}.get(what) != w.get("want"):
            wrong.append((w["said"], got))
    assert len(WORDINGS) > 2500 and not wrong


@pytest.mark.parametrize(
    "said, want",
    [
        ("play my video in picture and picture mode", "play"),  # the owner's words
        ("Play my video in picture in picture mode.", "play"),
        ("play this in PiP", "play"),
        ("PIP mode", "on"),
        ("put the video in P.I.P.", "on"),
        ("picture-in-picture please", "on"),
        ("put my YouTube video in Helium in picture in picture", "on in helium"),
        ("I want to watch this in picture in picture so I can take notes", "play"),
        ("play this video in a small floating window", "play"),
        ("turn picture in picture back on", "on"),
        ("turn off picture in picture", "back"),
        ("get out of picture in picture", "back"),
        ("move the video back to its page", "back"),  # was read as moving a file
        ("close the picture in picture window", "close"),
        ("close that little video", "close"),
        ("minimize this video into picture in picture", "on"),
    ],
)
def test_what_is_asked(said, want):
    assert files.file_request(said, "Safari") is None
    assert instant.match(said, platform="macos", app="Safari") == instant.Intent("float", text=want)


@pytest.mark.parametrize(
    "said",
    [
        "what is picture in picture", "how do I turn on picture in picture", "don't use picture in picture", "take a picture", "pip install requests",
        "play the latest MrBeast video in picture in picture", "find a video about picture in picture", "put this picture in my notes", "play the video", "make the video full screen",
        "put a video about cats in picture in picture", "move the picture in picture window to the left", "open the YouTube mini player", "play the small video", "close this window",
        "put this window in the corner", "open this video in a new window", "play this in picture in picture in Safari and in Helium",
    ],
)  # fmt: skip
def test_what_is_not(said):
    got = instant.match(said, platform="macos", app="Safari")
    assert got is None or got.kind != "float"


def test_only_on_a_mac():
    got = instant.match("picture in picture", platform="windows", app="Edge")
    assert got is None or got.kind != "float"


def test_what_looks_like_the_video():
    youtube = floating.rank(["video-stream", "html5-main-video"], "", 724, 1, False)  # no height before it starts
    player, plain, button = floating.rank(["html5-video-player"], "movie_player", 724, 408, False), floating.rank([], "", 640, 360, True), floating.rank([], "", 40, 40, True)
    assert youtube > player > plain > button == 0
    assert floating.rank([], "video-row", 1100, 120, False) == 0  # a strip across the page


@pytest.mark.parametrize("name, plays", [("Pause (k)", True), ("Play (k)", False), ("play", False), ("Pause", True), ("Play video", False), ("Playlist", None), ("Autoplay is on", None), ("Pause keyboard shortcut k", True)])
def test_the_players_button(monkeypatch, name, plays):
    monkeypatch.setattr(floating, "_get", lambda el, what: el.get(what))
    assert floating._button([{"AXRole": "AXButton", "AXTitle": name}])[1] is plays


@pytest.mark.parametrize("button, found", [("Play", 1), ("Send", 0)])
def test_a_page_without_a_player_is_left_alone(monkeypatch, button, found):
    """Its blocks are as big as a video; each would have had its menu opened."""
    block = {"AXRole": "AXGroup", "AXDOMClassList": ["lightbox-cover"], "size": (640, 360)}
    page = {"AXRole": "AXWebArea", "AXChildren": [block, {"AXRole": "AXButton", "AXTitle": button}]}
    monkeypatch.setattr(floating, "_get", lambda el, what: el.get(what))
    monkeypatch.setattr(floating, "_size", lambda el: el.get("size", (0, 0)))
    assert len(floating._videos({"AXRole": "AXWindow", "AXChildren": [page]})[0]) == found


def test_the_item_in_the_menu():
    for title in ("Picture in Picture", "Enter Picture in Picture", "Exit Picture in Picture", "Picture-in-Picture"):
        assert floating._ITEM.fullmatch(title)
    assert not floating._ITEM.fullmatch("Save Picture As…")


def test_the_process_that_does_it(monkeypatch):
    ran, says = [], [{"ok": True, "say": "Playing the video from Safari in picture in picture"}]

    def run(args, **_kw):
        ran.append(args[1:])
        return SimpleNamespace(stdout=json.dumps(says[-1]) if says[-1] else "", returncode=0)

    monkeypatch.setattr(floating.subprocess, "run", run)
    assert floating.change("play", "Safari").startswith("Playing") and ran[-1] == ["-m", "qwenfall.floating", "play", "", "Safari"]
    floating.change("on in helium", "Safari")
    assert ran[-1][2:] == ["on", "helium", "Safari"]
    for bad, words in (({"ok": False, "say": "No video is in picture in picture."}, "No video is"), (None, "did not work")):
        says.append(bad)
        with pytest.raises(placing.PlacingError, match=words):
            floating.change("back")


@pytest.mark.parametrize("mode, does", [("drive", True), ("dry-run", False)])
def test_in_a_session(monkeypatch, mode, does):
    did = []
    monkeypatch.setattr("qwenfall.server.session.sys.platform", "darwin")
    monkeypatch.setattr(floating, "change", lambda want, front="": did.append(want) or "Playing the video from Safari in picture in picture")

    async def go():
        async with client(mode, platform="macos", drive_consent=True) as (ws, s):
            await send(ws, "input.text.append", text="Play my video in picture in picture mode")
            done = await until(ws, "task.updated", state="done")
            await asyncio.wait_for(s.job, 3)
            return done["summary"]

    assert asyncio.run(go()) == ("Playing the video from Safari in picture in picture" if does else "Dry run, the video stays where it is")
    assert did == (["play"] if does else [])


@pytest.mark.parametrize("shared, want, asks", [("Helium", "play", "play in helium"), ("Google Chrome", "on in chrome", "on in google chrome"), ("Helium", "on in safari", None), ("Notes", "on", None)])
def test_private_mode_stays_in_the_shared_app(monkeypatch, shared, want, asks):
    from qwenfall.server.session import Session

    did = []
    monkeypatch.setattr(floating, "change", lambda want, front="": did.append(want))
    session = SimpleNamespace(state={"frontmost_app": "Safari"}, target_app=shared)
    if asks is None:
        with pytest.raises(placing.PlacingError, match="Private mode"):
            Session._float(session, want)
    else:
        Session._float(session, want)
    assert did == ([asks] if asks else [])
