"""One YouTube tab, not ten: a small model opens the same link again every turn,
and each new tab changes the screen, so it never looked like a repeat."""

import asyncio

import pytest

from qwenfall.brain.loop import link_key
from qwenfall.commands import parse_line
from qwenfall.decide.fake import FakeDecider
from brain_host import as_brain_host
from test_brain import _live, _screen_moves_after_each_action

LINK = 'open "https://www.youtube.com"'
TASK = "Can you open youtube.com on Zen?"


@pytest.fixture(autouse=True)
def mac(monkeypatch):
    as_brain_host(monkeypatch, "macos")


def run(script, task=TASK, finished=0.1):
    brain, provider, _, _ = _live(
        script,
        FakeDecider({"risk": 0, "step_done": finished}),
        early_done_threshold=None,
        platform="macos",
        app_client=True,
        max_turns=10,
    )
    _screen_moves_after_each_action(brain)
    ran = brain._ran
    result = asyncio.run(brain.run(task))
    return result, provider, [c.raw for c in ran]


def test_the_same_link_every_turn_opens_once_and_the_run_ends():
    result, provider, ran = run(LINK + "\n")
    assert ran == [LINK]
    assert result.status == "unverified" and "opened once" in result.error and result.turns == 3
    told = [c["messages"][1].content for c in provider.calls]
    assert "Do not open it again" in told[1] and "was not opened again" in told[2]


def test_done_after_the_first_open_is_done():
    result, _, ran = run([LINK + "\n", 'done "YouTube is open"\n'], finished=0.95)
    assert ran == [LINK] and result.status == "done"


def test_the_step_after_a_skipped_link_still_runs():
    _, _, ran = run([LINK + "\n", LINK + "\npress tab\n", 'say "ok"\n'], task="open youtube.com and press tab")
    assert ran == [LINK, "press tab"]


def test_another_link_and_as_many_as_asked_for_run():
    other = 'open "https://example.com"'
    assert run([LINK + "\n", other + "\n", 'say "ok"\n'])[2] == [LINK, other]
    assert run([LINK + "\n"] * 3 + ['say "ok"\n'], task="open three tabs with youtube.com")[2] == [LINK] * 3


def test_one_address_however_it_is_written():
    keys = {
        link_key(parse_line(f'open "{x}"')) for x in ("youtube.com", "https://www.youtube.com/", "http://youtube.com")
    }
    assert keys == {"youtube.com"}
    assert link_key(parse_line('open "Safari"')) is None and link_key(parse_line("press tab")) is None
