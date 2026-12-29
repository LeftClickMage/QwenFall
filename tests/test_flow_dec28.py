"""What goes to the bubble with line breaks or from web pages (28 December 2026)."""

import asyncio
import json
from types import SimpleNamespace

from tantis.brain.point_asks import Ask
from tantis.brain.point_session import OFFLINE, Pointer
from tantis.server.session import Session


class Ws:
    def __init__(self):
        self.sent = []

    async def send(self, raw):
        self.sent.append(json.loads(raw)["data"])


def said(text, **more):
    ws = Ws()
    me = SimpleNamespace(ws=ws, id="s", clock=SimpleNamespace(now=lambda: 1.0))
    asyncio.run(Session.emit(me, "say", text=text, **more))
    return ws.sent[0]


def test_text_with_line_breaks_goes_out_as_written():
    assert said("Two ways:\n- one\n- two")["written"] is True
    assert said("It was in 1969.\n\nI did not check this online.")["written"] is True
    assert "written" not in said("Link copied")
    assert "written" not in said("Link copied\n")


def read(looked):
    async def lookup(_question):
        return looked

    pointing = Pointer.__new__(Pointer)
    pointing.sources, pointing.read_on = "", []
    steps, answer = asyncio.run(pointing.steps_for(Ask(thing="turn on the zzq mode", words="How do I turn on the zzq mode", how=True, app="Zzq"), "Zzq", lookup))
    return pointing, steps, answer


def test_the_sites_of_an_answer_are_not_part_of_its_words():
    pointing, _, answer = read(SimpleNamespace(steps=[], answer="It is in the View menu.", sources=[("t", "https://www.wikihow.com/x")], why=""))
    assert answer == "It is in the View menu."
    assert pointing.read_on == [{"name": "wikihow.com", "url": "https://www.wikihow.com/x"}]


def test_steps_keep_their_sites_too_and_offline_says_so_in_words():
    pointing, steps, _ = read(SimpleNamespace(steps=['Click "View".'], answer="", sources=[("t", "https://rei.com/a")], why=""))
    assert steps and [s["name"] for s in pointing.read_on] == ["rei.com"] and not pointing.sources
    pointing, _, answer = read(SimpleNamespace(steps=[], answer="It is in View.", sources=[], why="offline"))
    assert answer.endswith(OFFLINE) and not pointing.read_on
