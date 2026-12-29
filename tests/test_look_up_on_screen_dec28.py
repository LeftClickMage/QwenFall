"""The owner, 28 December, afternoon: "look up X" puts it on the screen; Hidden Lookup runs by itself where the model does
not know, or when it is called by its name: "use look up to find X"."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from tantis import instant, online
from tantis.brain import lookup, lookup_asks
from test_hidden_lookup_dec28 import Says, brain, looked_for, session

GOOGLE = "https://www.google.com/search?q="


@pytest.mark.parametrize(
    "said, address",
    [
        ("look up penguins", GOOGLE + "penguins"),
        ("Can you look up how to make a fire?", GOOGLE + "how+to+make+a+fire"),
        ("lookup the Eiffel Tower", GOOGLE + "the+Eiffel+Tower"),
        ("look-up capybaras", GOOGLE + "capybaras"),
        ("look penguins up", GOOGLE + "penguins"),
        ("um, can you like look up that new Zelda game?", GOOGLE + "new+Zelda+game"),
        ("so, uh, like, can you look up, um, facts about, like, the deep ocean?", GOOGLE + "facts+about+the+deep+ocean"),
        ("can you look up some information on the history of jazz", GOOGLE + "the+history+of+jazz"),
        ("look up how tall the Eiffel Tower is", GOOGLE + "how+tall+the+Eiffel+Tower+is"),
        ("look up how tall Shaquille O'Neal is", GOOGLE + "how+tall+Shaquille+O%27Neal+is"),
        ("look up where koalas come from", GOOGLE + "where+koalas+come+from"),
        ("can you look up the weather", GOOGLE + "the+weather"),
        ("look up penguins on google", GOOGLE + "penguins"),
        ("look up wikipedia", "https://www.wikipedia.org"),
        ("look up pictures of capybaras", GOOGLE + "capybaras&udm=2"),
        ("can you look up a photo of the Eiffel Tower", GOOGLE + "Eiffel+Tower&udm=2"),
        ("lookup capybara photos", GOOGLE + "capybara&udm=2"),
        ("lookup penguins on youtube", "https://www.youtube.com/results?search_query=penguins"),
    ],
)
def test_look_up_opens_it_on_the_screen(said, address):
    found = instant.match(said, platform="macos", app="Zen")
    assert found is not None and (found.kind, found.text) == ("open", address)


@pytest.mark.parametrize(
    "said",
    [
        "look up the", "look up the weather in", "look up what is", "look up how to", "look up pictures of", "look up how tall he is", "look up penguins and tell me how tall they are", "look up capybara pictures and save them",
        "look up my flight status", "look up who has 555-201-3344", "look up at the sky", "look it up", "look up a YouTube video by Mr Beast", "look up how this works",
        "look up the best places in New Jersey and put a summary in a new note", "use look up to find penguins", "how do I make a fire", "Look up Bows B-O-S-E",
        "look up some info on quantum computing from a few different tech blogs",
    ],
)  # fmt: skip
def test_not_one_search(said):
    assert instant.match(said, platform="macos", app="Zen") is None


@pytest.mark.parametrize(
    "said, what",
    [
        ("use look up to find who won the game last night", "who won the game last night"),
        ("Can you use lookup to find how long cold brew rests?", "how long cold brew rests"),
        ("use the look-up to find out why my dishwasher is loud", "why my dishwasher is loud"),
        ("use hidden lookup and tell me the mayor of Detroit", "the mayor of Detroit"),
        ("using look up, who is the CEO of Nintendo", "who is the CEO of Nintendo"),
        ("find the population of Ohio using look up", "the population of Ohio"),
        ("do a hidden lookup on penguins", "penguins"),
        ("use look up", ""),
        ("use look up for that", ""),
        ("use vlookup to find the price in Excel", None),
        ("use the lookup function in Excel", None),
        ("use look up to find penguins and put it in my notes", None),
        ("look up penguins", None),
        ("how do I use look up tables", None),
    ],
)
def test_hidden_lookup_by_its_name(said, what):
    assert lookup_asks.uses(said) == what


def check(s, said):
    return asyncio.run(s.check_lookup(brain(Says("x")), SimpleNamespace(title=said), said))


def test_look_up_never_starts_the_hidden_one(monkeypatch):
    asked = looked_for(monkeypatch, lookup.Looked(answer="Found it."))
    for said in ("look up penguins", "look up penguins and tell me how tall they are", "search the web for tiger stripes"):
        assert check(session({"page.read"}, []), said) == (said, None)
    assert not asked
    for said in ("whats the weather today", "find out about black holes", "use look up to find penguins"):
        assert check(session({"page.read"}, []), said)[1].summary == "Found it."
    assert len(asked) == 3


def test_private_things_and_no_internet(monkeypatch):
    asked = looked_for(monkeypatch, lookup.Looked(answer="Found it."))
    _, result = check(session({"page.read"}, []), "look up who has 555-201-3344")
    assert "will not send" in result.summary and not asked

    async def gone(*a):
        return True

    monkeypatch.setattr(online, "offline", gone)
    _, result = check(session({"page.read"}, []), "look up how long cold brew rests")
    assert result is not None and not asked


@pytest.mark.parametrize("off", [False, True])
def test_over_the_wire(monkeypatch, off):
    """The words come in: a page opens and nothing is looked up out of sight. Without internet it is answered instead."""
    from tantis.providers.fake import FakeProvider
    from tantis.server.session import Session
    from test_server import client, send

    async def offline(*a):
        return off

    asked, opened = looked_for(monkeypatch, lookup.Looked(answer="x")), []
    monkeypatch.setattr(online, "offline", offline)
    monkeypatch.setattr(FakeProvider, "brief", True, raising=False)
    monkeypatch.setattr(Session, "scripted_ok", lambda self, mode: True)

    async def told(self, b, question):
        return await self._told(b, "From memory.")

    monkeypatch.setattr(Session, "_from_memory", told)
    monkeypatch.setattr(Session, "start_instant", lambda self, text, intent, *a, **kw: opened.append(intent.text))

    async def go():
        async with client("background", capabilities=["page.read", "lookup"]) as (ws, s):
            await send(ws, "input.text.append", text="look up penguins")
            async with asyncio.timeout(10):
                while not opened:
                    try:
                        e = json.loads(await asyncio.wait_for(ws.recv(), 0.1))
                    except TimeoutError:
                        continue
                    if e["type"] == "say":
                        opened.append(e["data"]["text"])

    asyncio.run(go())
    assert not asked and opened == (["From memory."] if off else [GOOGLE + "penguins"])


def test_the_page_of_a_look_up_stays_open():
    from tantis.server.tidying import tabs_after

    for said in ("look up penguins", "look up how tall the Eiffel Tower is", "Search Google for who designed the first dive watch", "look up pictures of capybaras"):
        assert tabs_after(said) == "", said
    assert tabs_after("look up penguins and tell me how tall they are") == "close"
