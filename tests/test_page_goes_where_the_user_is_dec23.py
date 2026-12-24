"""23 December 2026: with Safari in front and Zen the default browser, a page that a task opened went to Zen."""

import asyncio

import pytest

from brain_host import as_brain_host
from test_background_recovery import ack, client, frame, planner, send, until


def sent(monkeypatch, app, task="look this up for me and tell me what it says", lines=('open "https://example.com/a"',)):
    as_brain_host(monkeypatch, "macos")
    planner(monkeypatch, [[*lines], ['done "read"']], [])
    got = []

    async def run():
        async with client("drive", platform="macos", drive_consent=True) as (ws, s):
            s.cfg.provider, s.confirmations = "openrouter:test/planner", False
            await send(ws, "client.state", frontmost_app=app)
            await send(ws, "input.text.append", text=task)
            seq = 18
            while not got or not got[-1]["line"].startswith("done"):
                c = (await until(ws, "computer.commands"))["cmds"][0]
                got.append(c)
                await ack(ws, c)
                await ws.send(frame(seq, ("gray", "white", "navy")[seq % 3]))
                await send(ws, "media.frame.meta", seq=seq, display=7, changed_rect=[0, 0, 90, 40])
                seq += 1
            await asyncio.wait_for(asyncio.shield(s.job), 5)

    asyncio.run(run())
    return got[:-1]


@pytest.mark.parametrize("app, browser", [("Safari", "Safari"), ("Helium", "Helium"), ("Notes", None)])
def test_the_browser_in_front_gets_the_page(monkeypatch, app, browser):
    (one,) = sent(monkeypatch, app)
    assert one["line"].startswith("open ") and one.get("browser") == browser


def test_a_browser_that_is_named_comes_first(monkeypatch):
    (one,) = sent(monkeypatch, "Safari", "open the example page on Helium and tell me what it says")
    assert one["browser"] == "Helium"


@pytest.mark.parametrize("address", ["https://example.com/a", "example.com/a"])
def test_in_zen_it_is_a_tab(monkeypatch, address):
    """From outside, Zen shows it in a "little window" of its own, without tabs."""
    got = sent(monkeypatch, "Zen", lines=[f'open "{address}"'])
    assert [c["line"] for c in got] == ["press cmd+t", 'type "https://example.com/a "', "press return"]
    assert len({c["cmd_id"] for c in got}) == 3


@pytest.mark.parametrize("app, browser", [("Safari", "Safari"), ("Helium", "Helium"), ("Notes", None)])
def test_a_page_opened_at_once_goes_there_too(monkeypatch, app, browser):
    """Live, 23 December: "google harbor seals" with one browser in front opened in the other, the default one."""
    as_brain_host(monkeypatch, "macos")
    planner(monkeypatch, [], [])

    async def run():
        async with client("drive", platform="macos", drive_consent=True) as (ws, s):
            s.confirmations = False
            await send(ws, "client.state", frontmost_app=app)
            await send(ws, "input.text.append", text="google harbor seals")
            one = (await until(ws, "computer.commands"))["cmds"][0]
            await ack(ws, one)
            await asyncio.wait_for(asyncio.shield(s.job), 5)
            return one

    one = asyncio.run(run())
    assert one["line"].startswith("open ") and "harbor+seals" in one["line"] and one.get("browser") == browser
