"""Timers, reminders and dark mode by rule (28 December). Nothing here talks to macOS: `_run` is a fake, so no
permission is asked and the Mac's looks do not change."""

import asyncio
import json
import subprocess
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import brain_host
import pytest

from tantis import chores, likes
from tantis.brain import chore
from tantis.config import Config
from tantis.server.session import Session
from tantis.wordings import without_ums

NOW = datetime(2026, 12, 28, 14, 30)  # a Monday


@pytest.mark.parametrize(("said", "length", "name"), [
    ("set a timer for 10 minutes", 600, ""), ("Set a timer for five minutes.", 300, ""), ("set a 5 minute timer", 300, ""), ("10-minute timer", 600, ""),
    ("timer 10 minutes", 600, ""), ("start a pasta timer for 8 minutes", 480, "pasta"), ("set a timer for an hour and a half", 5400, ""),
    ("set a timer for 1 minute and 30 seconds", 90, ""), ("set a timer for 10 minutes for the eggs", 600, "eggs"), ("can you set a timer for half an hour please", 1800, ""),
    ("count down from 30 seconds", 30, ""), ("wake me up in 20 minutes", 1200, "wake up"), ("set a timer for twenty five minutes", 1500, ""),
])  # fmt: skip
def test_a_timer_is_asked_for(said, length, name):
    c = chores.asked(said, NOW)
    assert (c.kind, c.seconds, c.name) == ("timer", length, name)


@pytest.mark.parametrize(("said", "title", "when"), [
    ("Remind me to call mom in 30 minutes", "call mom", datetime(2026, 12, 28, 15, 0)),
    ("remind me in 20 minutes to check the oven", "check the oven", datetime(2026, 12, 28, 14, 50)),
    ("remind me at 5 to call Nora", "call Nora", datetime(2026, 12, 28, 17, 0)),
    ("remind me at 9 to call Nora", "call Nora", datetime(2026, 12, 28, 21, 0)),
    ("remind me at 7:30 am to stretch", "stretch", datetime(2026, 12, 29, 7, 30)),
    ("remind me to stretch at five thirty", "stretch", datetime(2026, 12, 28, 17, 30)),
    ("remind me tomorrow to water the plants", "water the plants", datetime(2026, 12, 29, 9, 0)),
    ("remind me tomorrow at 4 to water the plants", "water the plants", datetime(2026, 12, 29, 16, 0)),
    ("remind me on Friday at 3pm to submit the form", "submit the form", datetime(2027, 1, 1, 15, 0)),
    ("set a reminder to feed the cat tonight", "feed the cat", datetime(2026, 12, 28, 20, 0)),
    ("remind me that I need to email Casey tonight", "email Casey", datetime(2026, 12, 28, 20, 0)),
    ("remind me to buy milk", "buy milk", None),
    ("remind me in 2 days to pay Jordan back", "pay Jordan back", datetime(2026, 12, 30, 9, 0)),
    ("remind me to text Nora please", "text Nora", None),
])  # fmt: skip
def test_a_reminder_is_asked_for(said, title, when):
    c = chores.asked(said, NOW)
    assert (c.kind, c.name, c.when) == ("remind", title, when)


@pytest.mark.parametrize("said", [
    "set a timer for 10 minutes on my phone", "set a sleep timer for 30 minutes", "set a timer in the Clock app", "set a timer for 10 minutes and play music",
    "how do I set a timer for 10 minutes", "set a timer", "set a timer for 30 hours", "don't set a timer for 10 minutes", "skip 10 minutes", "what is a 10 minute timer",
    "start the video at 10 minutes", "cancel the meeting", "stop the video",
    "remind me to call Nora when I get home", "remind me to call Nora every Monday", "remind me to call Nora after class", "remind me to pay rent on the 1st",
    "remind me next Friday to call Nora", "remind me to submit it by January 5", "remind me to call back between four and five", "end this window's timer", "remind me to stretch in the afternoon", "remind me what I was doing", "remind me how to tie a tie", "remind me in a bit to stretch",
    "open Reminders", "delete my reminders", "what are my reminders",
    "turn on dark mode on YouTube", "switch to dark mode in Safari", "turn on dark mode for this website", "what is dark mode", "dark mode",
    "how do I turn on dark mode", "turn off dark mode in Slack", "make this page dark",
    "open my calendar", "add an event to my calendar", "what do I have to do today", "put lunch on my calendar tomorrow", "what's on my screen",
])  # fmt: skip
def test_look_alikes_are_left_alone(said):
    assert chores.asked(said, NOW) is None


@pytest.mark.parametrize(("said", "want"), [
    ("turn on dark mode", "on"), ("Turn dark mode off.", "off"), ("switch to light mode", "off"), ("turn off light mode", "on"), ("dark mode on", "on"),
    ("enable dark mode on my mac", "on"), ("toggle dark mode", "toggle"), ("can you switch my mac to light mode", "off"),
])  # fmt: skip
def test_dark_mode_is_asked_for(said, want):
    c = chores.asked(said, NOW)
    assert (c.value if c else None) == want


@pytest.mark.parametrize(("said", "which"), [
    ("what's on my calendar today", "today"), ("What is on my calendar?", "today"), ("what's on my schedule tomorrow", "tomorrow"), ("what's my next event", "next"),
    ("when is my next meeting", "next"), ("do I have any events today", "today"), ("do I have anything on my calendar tomorrow", "tomorrow"),
    ("what meetings do I have today", "today"), ("check my calendar", "today"),
])  # fmt: skip
def test_the_calendar_is_asked_for(said, which):
    c = chores.asked(said, NOW)
    assert (c.kind, c.value) == ("calendar", which)


class Mac:
    """osascript, defaults, afplay: what was run, and the answers."""

    def __init__(self, dark=False, refuse=""):
        self.ran, self.dark, self.refuse = [], dark, refuse

    def __call__(self, command, timeout=0):
        self.ran.append(command)
        if command[0].endswith("defaults"):
            return subprocess.CompletedProcess(command, 0 if self.dark else 1, "Dark\n" if self.dark else "", "")
        if self.refuse and "tell application" in command[2]:
            return subprocess.CompletedProcess(command, 1, "", self.refuse)
        return subprocess.CompletedProcess(command, 0, "", "")


def go(monkeypatch, tmp_path, *said, mac=None, mode="drive", capabilities=(), reply=None, wait=0.0):
    brain_host.as_brain_host(monkeypatch, "macos")
    monkeypatch.setattr(chore, "_run", mac := mac or Mac())
    monkeypatch.setattr(chore.sys, "platform", "darwin")
    chore._timers.clear()
    chore._waits.clear()
    says, errors, planned = [], [], []

    async def quiet(*_a, **_k):
        pass

    s = Session(Config(provider="fake", decider="fake", data_dir=str(tmp_path)), ws=SimpleNamespace(send=quiet))
    s.platform, s.mode, s.capabilities = "macos", mode, set(capabilities)

    async def emit(kind, **data):
        if kind == "say":
            says.append(data["text"])
        elif kind == "error":
            errors.append(data["message"])
        elif kind == "calendar.query":
            s.resolve(data["query_id"], reply(data) if reply else None)

    async def plan(b, t, *_):
        planned.append(t.title)

    s.emit, s.label, s.plan, s.publish_tasks = emit, quiet, plan, quiet
    s.validate_mode = lambda *_: None

    async def run():
        for text in said:
            await s.start(text, user=True)
            await s.job
        if wait:
            await asyncio.sleep(wait)

    asyncio.run(run())
    return SimpleNamespace(says=says, errors=errors, mac=mac, session=s)


def test_a_timer_is_set_asked_about_and_cancelled(monkeypatch, tmp_path):
    r = go(monkeypatch, tmp_path, "set a timer for 10 minutes", "how long is left", "cancel the timer")
    assert r.says[0] == "Timer set for 10 minutes" and "left on the 10 minute timer" in r.says[1] and r.says[2] == "Cancelled the 10 minute timer"
    assert not r.errors and json.loads((tmp_path / "timers.json").read_text()) == []


def test_it_rings_with_words_a_notification_and_a_sound(monkeypatch, tmp_path):
    r = go(monkeypatch, tmp_path, "set a timer for 1 second for the tea", wait=1.6)
    assert r.says[-1] == "Time's up: your tea timer is done"
    assert any("display notification" in x for c in r.mac.ran for x in c) and [c for c in r.mac.ran if c[0].endswith("afplay")]


def test_of_two_timers_it_asks_which(monkeypatch, tmp_path):
    r = go(monkeypatch, tmp_path, "set a timer for 10 minutes", "set a pasta timer for 8 minutes", "cancel the timer", "cancel the pasta timer", "cancel all timers")
    assert "Say which one" in r.errors[0] and r.says[-2:] == ["Cancelled the pasta timer", "Cancelled the 10 minute timer"]


def test_a_timer_written_down_is_taken_up_again(monkeypatch, tmp_path):
    (tmp_path / "timers.json").write_text(json.dumps([{"id": "a", "due": time.time() - 5, "seconds": 60, "name": ""}, {"id": "b", "due": time.time() - 90000, "seconds": 60, "name": "old"}]))
    monkeypatch.setattr(chore, "_run", Mac())
    chore._timers.clear()
    chore._waits.clear()
    said = []

    class App:
        local, cfg = False, Config(data_dir=str(tmp_path))

        async def emit(self, kind, **data):
            said.append(data["text"])

    async def run():
        app = App()
        chore.arrived(app)
        await asyncio.sleep(0.2)

    asyncio.run(run())
    assert said == ["Time's up: your 1 minute timer is done"] and not chore._timers


def test_without_a_timer_the_model_is_asked_about_the_time(monkeypatch, tmp_path):
    chore._timers.clear()
    brain_host.as_brain_host(monkeypatch, "macos")
    s = SimpleNamespace(local=False, platform="macos", target_app=None, capabilities=set())
    assert chore.wanted(s, "how long is left", "drive") is None and chore.wanted(s, "cancel the timer", "drive") is None
    assert chore.wanted(s, "what's on my calendar today", "drive") is None  # no app that reads it
    assert chore.wanted(s, "set a timer for 5 minutes", "guide") is None
    s.target_app = "Zen"
    assert chore.wanted(s, "turn on dark mode", "drive") is None and chore.wanted(s, "set a timer for 5 minutes", "drive")


def test_a_reminder_goes_to_reminders_as_arguments_not_as_script(monkeypatch, tmp_path):
    r = go(monkeypatch, tmp_path, 'remind me to say "hi" to Nora')
    (command,) = r.mac.ran
    assert command[-1] == 'say "hi" to Nora' and "hi" not in command[2] and r.says == ['Added to Reminders: say "hi" to Nora']


def test_a_refusal_is_a_plain_sentence(monkeypatch, tmp_path):
    r = go(monkeypatch, tmp_path, "remind me in 20 minutes to stretch", mac=Mac(refuse="execution error: Not authorized to send Apple events to Reminders. (-1743)"))
    assert r.errors == r.says and "does not let me use Reminders" in r.says[0] and "Automation" in r.says[0]


@pytest.mark.parametrize(("dark", "said", "sets", "says"), [
    (False, "turn on dark mode", "true", "Dark mode is on."),
    (True, "turn on dark mode", None, "Dark mode is on already."),
    (True, "switch to light mode", "false", "Light mode is on."),
    (False, "turn off dark mode", None, "Light mode is on already."),
    (True, "toggle dark mode", "false", "Light mode is on."),
])  # fmt: skip
def test_the_mac_is_changed_only_when_it_is_not_so_already(monkeypatch, tmp_path, dark, said, sets, says):
    r = go(monkeypatch, tmp_path, said, mac=Mac(dark))
    changed = [c[2] for c in r.mac.ran if "osascript" in c[0]]
    assert r.says == [says] and (not changed if sets is None else changed[0].endswith(f"set dark mode to {sets}"))


def test_dry_run_changes_nothing(monkeypatch, tmp_path):
    r = go(monkeypatch, tmp_path, "turn on dark mode", "remind me to buy milk", "set a timer for 1 minute", mode="dry-run")
    assert r.mac.ran == [] and r.says == ["Would turn dark mode on", "Would add a reminder: buy milk", "Would set a timer for 1 minute"] and not chore._timers


def _day(data):
    start = datetime.fromtimestamp(data["start"])
    at = lambda h, m=0: start.replace(hour=h, minute=m).timestamp()  # noqa: E731
    return {"status": "ok", "events": [{"title": "Lab", "start": at(15), "end": at(16, 30), "all_day": False}, {"title": "Holiday", "start": at(0), "end": at(23, 59), "all_day": True}]}


def test_the_calendar_is_read_out(monkeypatch, tmp_path):
    r = go(monkeypatch, tmp_path, "what's on my calendar today", capabilities=["calendar"], reply=_day)
    assert r.says == ["Today: Holiday (all day); 3:00 PM to 4:30 PM: Lab"]


@pytest.mark.parametrize(("reply", "part"), [(lambda d: {"status": "denied"}, "Calendars"), (lambda d: {"status": "error"}, "could not read"), (None, "did not answer")])
def test_a_calendar_that_may_not_be_read(monkeypatch, tmp_path, reply, part):
    r = go(monkeypatch, tmp_path, "what's on my calendar today", capabilities=["calendar"], reply=reply)
    assert part in r.says[0]


def test_the_wordings_of_the_local_model():
    """gemma4:26b's, the ones that were read rightly on 28 December (also under "none": the look-alikes left alone, and
    the time, which the Mac tells by itself since 29 December: test_told_by_the_mac_dec29.py)."""
    wrong = []
    for line in (Path(__file__).parent / "data" / "chores_wordings_dec28.jsonl").read_text().splitlines():
        row = json.loads(line)
        said = without_ums(row["said"])
        c = chores.asked(said, NOW)
        got = c.kind if c and c.kind != "told" else "subscribe" if likes.asked(said) == "subscribe" else "none"
        if got != row["want"]:
            wrong.append((got, row["said"]))
    assert not wrong
