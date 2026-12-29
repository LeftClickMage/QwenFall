"""28 December, the owner on the price of a crane in a video: "use the name to use lookup to find the price. If it then cannot find
the price, say that it couldn't find it". On that day Google's page for the question had only building cranes with their prices, and
DuckDuckGo's had the thing itself. The pages here are made after those two, with a made-up maker."""

import asyncio
from datetime import date

import pytest

from tantis.brain import lookup, named_lookup as nl, thing_asks

NAME = "Velora 26ft (8m) manual telescopic crane"
ASKED = thing_asks.look_up_question(thing_asks.Fact("price", "crane"), NAME)
BUILDING = [
    ("Telescopic Boom Lifts For Sale - 119 Listings", "https://lifts.example/list", "Telescopic Boom Lifts USD $25,100. Payments as low as USD $533.30"),
    ("Tower Cranes for Sale", "https://towers.example/sale", "There are 110 new and 555 used cranes with an average price of $9,850."),
]  # fmt: skip
OWN = [
    ("Velora 26ft Mini Jib - Protools", "https://protools.example/velora-26ft", "The Velora CRANE-26FT is priced at about US$3,499.99; prices vary by retailer."),
    ("Cranes For Sale - 10,547 Listings", "https://trader.example/all", "Listings with prices from $1 to $6,340,000."),
]  # fmt: skip


def html(rows) -> str:
    return "<html><body><h1>Search Results</h1>" + "".join(f'<div><a href="{url}"><h3>{title}</h3></a></div><div><p>{text}</p></div>' for title, url, text in rows) + "</body></html>"


class Reads:
    """Answers with the first line of the text that has a price in it, as the 4B does."""

    def __init__(self):
        self.asked = []

    async def stream(self, messages, *, images=(), tools=(), max_tokens=800):
        self.asked.append(messages[-1].content)
        text = messages[-1].content
        yield next((line for line in text.splitlines() if "$" in line), "NONE")


def run(duck, google, pages=None):
    seen, model = [], Reads()

    async def source(url):
        seen.append(url)
        return (html(duck if "duckduckgo" in url else google), url) if "duckduckgo" in url or "google" in url else None

    async def fetch(url):
        return ((pages or {})[url], url, "ok") if url in (pages or {}) else ("", url, "refused")

    return asyncio.run(nl.look_up(ASKED, NAME, source, model, priced=thing_asks.asks_the_price(ASKED), fetch=fetch, today=date(2026, 12, 28))), seen, model


@pytest.mark.parametrize("name, words, numbers", [
    (NAME, ["velora"], []), ("DJI Ronin RS 4 Pro", ["dji", "ronin", "rs", "pro"], ["4"]), ("Sony FX3", ["sony", "fx3"], []), ("a small crane", [], []), ("GoPro HERO13 Black", ["gopro", "hero13", "black"], []),
])  # fmt: skip
def test_the_words_that_name_a_thing(name, words, numbers):
    assert nl.keys(name) == (words, numbers)


@pytest.mark.parametrize("line, name, is_it", [
    ("The Velora CRANE-26FT is priced at $3,499", NAME, True), ("Tower cranes with an average price of $9,850", NAME, False),
    ("DJI RS 4 Pro gimbal, $869", "DJI RS 4 Pro", True), ("DJI RS 3 Pro gimbal, $599", "DJI RS 4 Pro", False),
    ("Sony FX-3 body $3,899", "Sony FX3", True), ("Sony FX30 body $1,799", "Sony FX3", False), ("Sony a7 IV", "Sony FX3", False),
])  # fmt: skip
def test_whose_price_it_is(line, name, is_it):
    assert nl.says(line, name) is is_it


def test_its_own_price_is_told():
    got, seen, model = run(OWN, BUILDING)
    assert got and "$3,499.99" in got.answer and "duckduckgo" in seen[0] and len(seen) == 1
    assert "6,340,000" not in model.asked[0] and got.sources[0][0] == "DuckDuckGo"


def test_the_price_of_other_cranes_is_not():
    got, seen, model = run(BUILDING, BUILDING)
    assert not got and got.why == "nothing found" and len(seen) == 2 and not model.asked


def test_a_page_that_is_about_it_is_read():
    bare = [(OWN[0][0], OWN[0][1], "The jib of the pros."), OWN[1]]
    body = "<html><title>Velora 26ft Mini Jib</title><body><article><h1>Velora 26ft Mini Jib</h1>" + "<p>It is made of carbon fiber and carries a gimbal with a camera at its head for smooth moves over a crowd.</p><p>Its seven parts are pulled out by hand and locked with clamps, and one person sets it up in ten minutes on a tripod.</p>" + "<p>The Velora 26ft Mini Jib costs $3,399 with its bag.</p></article></body></html>"
    got, _, _ = run(bare, BUILDING, {OWN[0][1]: body})
    assert got and "$3,399" in got.answer and got.sources[0][1] == OWN[0][1]


def test_the_question_says_that_it_is_about_a_price():
    assert thing_asks.asks_the_price(ASKED) and not thing_asks.asks_the_price(thing_asks.look_up_question(thing_asks.Fact("weight", "crane"), NAME))


def test_a_robot_check_is_named():
    async def source(url):
        return "<html><body>Our systems have detected unusual traffic from your computer network. Please show you're not a robot</body></html>", "https://www.google.com/sorry/index"

    got = asyncio.run(nl.look_up(ASKED, NAME, source, Reads(), priced=True))
    assert not got and got.why in ("robot check", "nothing found") and isinstance(got, lookup.Looked)
