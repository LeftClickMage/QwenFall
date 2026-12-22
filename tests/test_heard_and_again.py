"""Short commands as speech-to-text wrote them, and "again" after a key (19 December 2026)."""

import asyncio

import pytest

from qwenfall.audio.utterance import clean_transcript
from brain_host import as_brain_host
from test_background_recovery import ack, client, frame, send, until


@pytest.mark.parametrize(
    "heard, meant",
    [
        ("Open you too.", "Open YouTube."), ("Open our eye.", "Open Orion."), ("Open all right.", "Open Orion."),
        ("Quit recast.", "Quit Raycast."), ("Cold down.", "Scroll down."), ("He skips the five minutes.", "Skip to five minutes."),
        ("Are you open all right?",) * 2, ("I told you too",) * 2, ("It skips the intro",) * 2, ("Open all right files",) * 2,
    ],
)  # fmt: skip
def test_misheard_commands(heard, meant):
    assert clean_transcript(heard) == meant


def test_again_repeats_the_last_key(monkeypatch):
    as_brain_host(monkeypatch, "macos")

    async def run():
        async with client("drive", platform="macos", drive_consent=True) as (ws, s):
            await ws.send(frame())
            for text, line in (
                ("zoom in", "press cmd+="),
                ("Again.", "press cmd+="),
                ("once more", "press cmd+="),
                ("scroll down", "scroll"),
                ("again", "scroll"),
            ):
                await send(ws, "input.text.append", text=text)
                cmd = (await until(ws, "computer.commands"))["cmds"][0]
                assert cmd["line"].startswith(line), text
                await ack(ws, cmd)
                while s.turn_busy():
                    await asyncio.sleep(0.01)

    asyncio.run(run())
