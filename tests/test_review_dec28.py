"""Faults that showed when every saved request was routed on `main` and after the night's merge (28 December, review)."""

import asyncio
from types import SimpleNamespace

import pytest
from test_point_dec28 import Client, planner_brain, seen, session

from tantis import sharing
from tantis.brain import lookup_asks, point_asks


@pytest.mark.parametrize(
    "said",
    ["what's Jordan's phone number", "what is Nora's address", "is Nora coming tonight", "what time is Jordan's flight tonight", "where does Jordan live",
     "tell me if I'm free after two tomorrow", "is he still coming tonight", "how much did we spend yesterday", "what's due tomorrow", "what about tomorrow",
     "show me the top comments from today", "what's happening on the tenth", "check if there is a time window for the delivery tomorrow",
     "what's the wifi password", "can u look at the description and tell me what's up", "look up how this works", "look up the meaning of this",
     "can you find out if the front door is locked"],
)  # fmt: skip
def test_the_users_own_matters_stay_on_the_mac(said):
    assert not lookup_asks.asked(said) and not lookup_asks.current(said) and not lookup_asks.may_ask_model(said)


@pytest.mark.parametrize("said", ["what's the weather today", "who is the current mayor of Chicago", "will we get rain tonight", "when does the next iPhone come out"])
def test_what_changes_is_still_looked_up(said):
    assert lookup_asks.current(said)


@pytest.mark.parametrize("said", ["send Nora the address", "text Jordan this address", "email Casey the current address"])
def test_an_address_is_not_the_pages_link(said):
    assert sharing.asked(said) is None


@pytest.mark.parametrize(
    "said,front",
    [("show me the next page", "Finder"), ("show me a page about coral reefs", "Zen"), ("mark a note saying walk the dog", "Finder"),
     ("how do I mute myself on Zoom", "Finder"), ("how do I close all my open tabs", "Finder"), ("how do I set a timer on my iphone", "Finder")],
)  # fmt: skip
def test_not_a_place_on_the_screen(said, front):
    assert point_asks.asks(said, front) is None


def test_a_window_that_is_asked_for_comes_forward(monkeypatch):

    client = Client(seen())

    async def run():
        s = session(client, "Finder")
        s.mode = "drive"
        s.brain = lambda *a, **k: planner_brain()
        s.scripted_ok = lambda mode: True
        s.window_wanted = lambda text, mode: SimpleNamespace(window=SimpleNamespace(id=7), only=False, sure=False)
        planned = []

        async def plan(*a, **k):
            planned.append(s.window_first.id)

        s.plan = plan
        await s.start("Show me the Start Page window", user=True)
        await s.job
        assert planned == [7]
        await s.close()

    asyncio.run(run())
    assert not client.of("point.query")


def test_words_filled_in_from_a_message_are_not_sent_to_a_search_engine():
    from tantis.server.looking import Looking

    s = SimpleNamespace(history=[("Text Jordan that I am late", "Sent.", True)])
    assert Looking._from_a_message(s, "who is Jordan Reed", "who is he")
    assert not Looking._from_a_message(s, "who is he", "who is he?")
    assert not Looking._from_a_message(SimpleNamespace(history=[("open Zen", "Opened.", True)]), "who is Ada Lovelace", "who is she")


def test_a_spoken_search_stays_instant_where_nothing_is_looked_up():
    from tantis.server.looking import Looking

    brief = SimpleNamespace(cfg=SimpleNamespace(provider="fake:demo"))
    assert not Looking.looks_up_here(brief, "dry-run") and not Looking.looks_up_here(brief, "drive")  # the scripted model writes long turns


def test_esc_ends_the_steps_that_the_brain_is_still_showing():
    from tantis.brain.point_session import Pointer

    async def run():
        p = Pointer(SimpleNamespace())
        p.follower = task = asyncio.create_task(asyncio.sleep(60))
        p.event({"kind": "dismiss", "x": 0, "y": 0})
        await asyncio.gather(task, return_exceptions=True)
        assert task.cancelled() and p.clicks.empty()

    asyncio.run(run())


@pytest.mark.parametrize("address", ["64:ff9b::7f00:1", "224.0.0.1", "127.0.0.1", "10.0.0.1"])
def test_no_page_is_fetched_from_an_address_that_is_not_on_the_open_internet(monkeypatch, address):
    from tantis.brain import products

    monkeypatch.setattr(products.socket, "getaddrinfo", lambda *a, **k: [(0, 0, 0, "", (address, 443))])
    assert not products.public("https://somewhere.example.org/")


def test_a_box_that_says_signature_is_one_beside_other_boxes():
    from tantis.brain import anyform
    from tantis.brain.forms import Field

    el = {"role": "AXTextField", "x": 10, "y": 300, "w": 200, "h": 24}
    fields = [Field("Email", "text", dict(el, y=100), "", True, []), Field("Signature", "text", dict(el), "", True, []), Field("Full name", "text", dict(el, y=400), "", True, [])]
    anyform.signatures(fields, [{"role": "AXStaticText", "x": 10, "y": 350, "w": 400, "h": 20, "title": "I certify that this is true"}])
    assert [bool(f.el.get("signature")) for f in fields] == [False, True, False]


@pytest.mark.parametrize("said,day,hour", [("remind me tonight at 12 to sleep", 1, 0), ("remind me tonight at 1 to sleep", 1, 1), ("remind me tonight at 9 to sleep", 31, 21)])
def test_tonight_at_twelve_is_midnight(said, day, hour):
    from datetime import datetime

    from tantis import chores

    when = chores.asked(said, datetime(2026, 12, 31, 10, 0)).when
    assert (when.day, when.hour) == (day, hour)


def test_a_model_that_does_not_answer_is_not_told_as_pages_without_an_answer():
    from tantis.server.looking import Looking

    class Dead:
        async def stream(self, *a, **k):
            raise ConnectionError("not running")
            yield ""

    class Alive:
        async def stream(self, *a, **k):
            yield "OK"

    assert not asyncio.run(Looking._model_answers(None, SimpleNamespace(provider=Dead())))
    assert asyncio.run(Looking._model_answers(None, SimpleNamespace(provider=Alive())))


@pytest.mark.parametrize("a,b", [("The X100 shoots 30 fps.", "The X100 shoots 20 frames a second."), ("The X100 has a screen of 3 inches.", "The X100 has a 5 inch screen.")])
def test_one_name_for_each_unit(a, b):
    from tantis.brain import research_paper as rp

    assert rp._other_amount(b, [a])
