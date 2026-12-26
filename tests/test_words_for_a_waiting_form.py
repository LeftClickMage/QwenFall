"""What is said to the question of an application belongs to it, and not to the instant commands."""

import asyncio
from types import SimpleNamespace

import brain_host
import pytest

from qwenfall import details
from qwenfall.config import Config
from qwenfall.server.session import Session

OPEN = {"Are you willing to work in-person?": ["Yes", "No"], "What is your top location preference?": ["Costa Mesa, CA (HQ)", "Ashville, OH"]}


titles = []


def heard(monkeypatch, text, open_=OPEN):
    """Where these words go: "instant", "form", or "anything" when they are read as a request of their own."""

    brain_host.as_brain_host(monkeypatch, "macos")

    async def run():
        async def send(raw):
            pass

        s = Session(Config(provider="fake", decider="fake"), ws=SimpleNamespace(send=send))
        went = []
        s.platform = "macos"
        s.state["frontmost_app"] = "Zen"
        s.form_open, s.form_needs, s.form_left, s.form_fresh = dict(open_), list(open_), s.clock.now(), True

        async def plan(_b, t, *_):
            went.append("form")
            titles.append(t.title)

        async def other(*_):
            went.append("anything")

        def run_instant_now(*_, **__):
            went.append("instant")

        s.plan = plan
        s.scripted_ok = lambda *_: True
        s.reword_or_plan = s.files_or_plan = s.exam_or_plan = other
        s.start_instant = run_instant_now
        await s.start(text, user=True)
        await asyncio.sleep(0)
        return went, s.form_fresh

    return asyncio.run(run())


@pytest.mark.parametrize("text", ["skip it", "just skip that one", "skip those questions and go on", "yes, and Ohio", "1. Yes 2. California", "yes and Costa Mesa"])
def test_it_goes_to_the_form(monkeypatch, text):
    assert heard(monkeypatch, text) == (["form"], False)


@pytest.mark.parametrize("text", ["skip the ad", "scroll down", "next tab", "pause the video"])
def test_a_command_stays_a_command(monkeypatch, text):
    assert heard(monkeypatch, text) == (["instant"], False)


def test_the_same_answer_twice_is_no_stutter(monkeypatch):
    three = {"Do you have a car?": ["Yes", "No"], "Do you have a boat?": ["Yes", "No"], "Current Title": []}
    assert heard(monkeypatch, "no, no, student", three)[0] == ["form"]
    assert titles[-1] == "no, no, student"


def test_what_skips_a_question():
    for t in ("skip it", "skip", "leave that one blank and go on", "pass", "next question"):
        assert details.skips_question(t), t
    for t in ("skip the ad", "skip 30 seconds", "skip to the end", "leave the window", "leave", "skip this song", "next video"):
        assert not details.skips_question(t), t
