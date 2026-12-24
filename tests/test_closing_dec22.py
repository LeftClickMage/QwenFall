""" "Close this window" closes that one window; "quit this window" quits its app (closing.py). The owner, 22 December."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from qwenfall import closing, instant
from qwenfall.wordings import without_ums
from routes import route
from test_server import client, send, until

# By a local model (gemma4:26b): "want" is what is closed or quit; without it, something else is asked.
WORDINGS = [json.loads(line) for line in (Path(__file__).parent / "data" / "close_wordings.jsonl").read_text().splitlines()]


def test_the_wordings_of_a_local_model():
    wrong = []
    for w in WORDINGS:
        got = route(without_ums(w["said"]), app="Safari")
        does = got[2] if got and got[:2] == ("instant", "close") else "quit" if got and got[:2] == ("instant", "quit") else ""
        if does != w.get("want", ""):
            wrong.append((w["said"], got))
    assert len(WORDINGS) > 1500 and not wrong


@pytest.mark.parametrize(
    "said, kind, text",
    [
        ("close this window", "close", "close"),
        ("Close the window.", "close", "close"),
        ("um, can you close this window please", "close", "close"),
        ("Could you possibly close my window now?", "close", "close"),
        ("shut window now", "close", "close"),
        ("close the Notes window", "close", "close notes"),
        ("this window is in my way, so close it", "close", "close"),
        ("quit this window", "quit", "Safari"),
        ("quit the window right now", "quit", "Safari"),
    ],
)
def test_what_is_asked(said, kind, text):
    got = instant.match(without_ums(said), platform="macos", app="Safari")
    assert got and (got.kind, got.text.lower()) == (kind, text.lower())


@pytest.mark.parametrize(
    "said",
    [
        "close this tab", "close all windows", "close the other window", "close every Safari window", "don't close this window",
        "leave the window open", "keep this window open", "the window on the left is in my way, so close it", "is this window closed",
        "how do I close this window", "reopen the closed window", "close the window in my bedroom", "close the settings window",
        "close this window and open Notes", "close the window in ten minutes", "minimize this window", "move this window to the left",
        "open a new window", "close picture in picture", "close",
    ],
)  # fmt: skip
def test_what_is_not(said):
    got = instant.match(said, platform="macos", app="Safari")
    assert got is None or got.kind not in ("close", "quit")


def test_only_on_a_mac():
    got = instant.match("close this window", platform="windows", app="Notepad")
    assert got is None or got.kind != "close"


def test_the_process_that_does_it(monkeypatch):
    ran, says = [], [{"ok": True, "say": "Closed the Notes window"}]

    def run(args, **_kw):
        ran.append(args[1:])
        return SimpleNamespace(stdout=json.dumps(says[-1]) if says[-1] else "", returncode=0)

    monkeypatch.setattr(closing.subprocess, "run", run)
    assert closing.change("close", "Notes") == "Closed the Notes window" and ran[-1] == ["-m", "qwenfall.closing", "", "Notes"]
    closing.change("close microsoft word", "Safari")
    assert ran[-1][2:] == ["microsoft word", "Safari"]
    for bad, words in (({"ok": False, "say": "Notes is not open."}, "Notes is not open"), (None, "could not be closed")):
        says.append(bad)
        with pytest.raises(closing.PlacingError, match=words):
            closing.change("close notes")


@pytest.mark.parametrize("mode, closes", [("drive", True), ("dry-run", False)])
def test_in_a_session(monkeypatch, mode, closes):
    did = []
    monkeypatch.setattr("qwenfall.server.session.sys.platform", "darwin")
    monkeypatch.setattr(closing, "change", lambda want, front="": did.append(want) or "Closed the Safari window")

    async def go():
        async with client(mode, platform="macos", drive_consent=True) as (ws, s):
            await send(ws, "input.text.append", text="Close this window.")
            done = await until(ws, "task.updated", state="done")
            await asyncio.wait_for(s.job, 3)
            return done["summary"]

    assert asyncio.run(go()) == ("Closed the Safari window" if closes else "Dry run, the window stays open")
    assert did == (["close"] if closes else [])
