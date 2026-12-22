"""The app takes pictures of the screen only while something is asked (20 December)."""

import asyncio
import json

from qwenfall.types import Frame
from test_autopilot import planner
from test_server import ack, client, send

JPEG = b"\xff\xd8jpeg"


def look(s):
    s.ring.push(Frame(JPEG, 1280, 800, s.clock.now()))


async def said(ws, kind):
    async with asyncio.timeout(8):
        while (e := json.loads(await ws.recv()))["type"] != kind:
            pass
    return e["data"]


async def looks_away(ws, s):
    await send(ws, "client.state", watching=False, frontmost_app="Orion")
    async with asyncio.timeout(3):
        while s.state.get("watching") is not False:
            await asyncio.sleep(0.01)


def test_the_last_pictures_are_dropped():
    async def go():
        async with client("drive", drive_consent=True) as (ws, s):
            look(s)
            look(s)
            assert len(s.ring.latest(8)) >= 2
            await looks_away(ws, s)
            assert s.ring.latest(8) == [] and s._validated_jpeg is None
            seq = s.ring.seq
            look(s)  # numbers go on
            assert s.ring.seq > seq

    asyncio.run(go())


def test_a_request_waits_for_a_new_picture(monkeypatch):
    """Never the screen from before the pause."""
    planner(monkeypatch, 'click 130 90\ndone "ok"\n')

    async def go():
        async with client("drive", drive_consent=True) as (ws, s):
            s.confirmations, s.cfg.provider = False, "openrouter:test/planner"
            look(s)
            await looks_away(ws, s)
            await send(ws, "input.text.append", text="archive it")
            assert (await said(ws, "task.updated"))["state"] == "active"  # what makes the app look
            await asyncio.sleep(0.2)
            new = s.clock.now()
            look(s)
            c = (await said(ws, "computer.commands"))["cmds"][0]
            await ack(ws, c)
            return s.ring.newest().t >= new, c["line"]

    fresh, line = asyncio.run(go())
    assert fresh and line.startswith("click 130 90")


def test_another_program_gets_a_picture_too():
    async def go():
        async with client("drive", drive_consent=True) as (ws, s):
            await looks_away(ws, s)
            asked = asyncio.create_task(s.call("observe"))
            assert (await said(ws, "computer.label.updated"))["label"] == "Working"
            look(s)
            assert (await asked)["seq"] == s.ring.seq
            assert (await said(ws, "computer.label.updated"))["label"] == "Listening"

    asyncio.run(go())
