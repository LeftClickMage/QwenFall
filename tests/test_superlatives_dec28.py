"""What has to be picked from many (brain/choosing.py): "the cheapest ...", "a good budget ...". Every product, shop and page
here is made up."""

import asyncio
from datetime import date
from types import SimpleNamespace
from urllib.parse import unquote_plus

import pytest

from tantis.brain import choosing, lookup
from tantis.brain.choosing import Source, asked

DAY = date(2026, 12, 28)
FILL = "<p>This page is about things that were made up for a test, and it goes on for a while so that it counts as one that was read. " + "Nothing in this part of it says anything at all about any of them. " * 5 + "</p>"


def article(title, *rows, links="", day=""):
    stamp = f'<meta property="article:modified_time" content="{day}T08:00:00Z">' if day else ""
    return f"<html><head><title>{title}</title>{stamp}</head><body><h1>{title}</h1>{''.join(f'<p>{r}</p>' for r in rows)}{links}{FILL}</body></html>"


def shop(name, rows):
    return [name, *(cell for title, price in rows for cell in (title, f"${price:,}.00", "a shop"))]


class Model:
    brief, name = True, "test"

    def __init__(self):
        self.replies, self.asked = ["NONE"], []

    async def stream(self, messages, **kw):
        self.asked.append(messages[-1].content)
        yield self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


class Web:
    """The result pages and the pages behind them."""

    def __init__(self, pages, links, offers, google=""):
        self.pages, self.links, self.offers, self.google, self.model, self.seen = pages, links, offers, google, Model(), []

    async def source(self, url):
        self.seen.append(url)
        if "google." in url:
            return f"<html><body><div>Search Results</div><div>{self.google or 'nothing here'}</div></body></html>", url
        said = unquote_plus(url)
        rows = next((shop(name, rows) for name, rows in self.offers.items() if f"q={name} " in said), None)
        if rows or "price" in said:
            return f"<html><body>{''.join(f'<div>{r}</div>' for r in rows or ['nothing'])}</body></html>", url
        return "<html><body>" + "".join(f'<h2><a href="{at}">{title}</a></h2><div>about it</div>' for title, at in self.links) + "</body></html>", url

    async def fetch(self, url):
        return (self.pages[url], url, "ok") if url in self.pages else ("", url, "no")


def look(question, web):
    return asyncio.run(lookup.look_up(question, web.source, web.model, fetch=web.fetch, today=DAY))


QUESTION = "find me the cheapest Orbo approved camera, even in the used market"


# ------------------------------------------------------------------ which questions
@pytest.mark.parametrize(
    "said, kind, low, what",
    [
        (QUESTION, "price", True, "Orbo approved camera"),
        ("what's the cheapest electric car in the US", "price", True, "electric car in the US"),
        ("which camera is the cheapest", "price", True, "camera"),
        ("which laptop costs the most", "price", False, "laptop"),
        ("what is the most expensive guitar", "price", False, "guitar"),
        ("what is the lightest full frame camera", "most", True, "full frame camera"),
        ("which tent weighs the least", "most", True, "tent"),
        ("which electric car has the longest range", "most", False, "electric car"),
        ("What is the good budget cinema mat box?", "advice", False, "budget cinema mat box"),
        ("best microphone for a podcast", "advice", False, "microphone for a podcast"),
        ("which tripod should I buy", "advice", False, "tripod"),
    ],
)
def test_taken(said, kind, low, what):
    choice = asked(said)
    assert (choice.kind, choice.low, choice.what) == (kind, low, what)
    assert choosing.of_shops(said) == (kind != "most")


@pytest.mark.parametrize(
    "said",
    [
        "best way to clean a camera", "what is the best time to visit Oslo", "how much is a Vela X7", "what is a good credit score", "what is a good budget for a wedding",
        "cheapest way to fly to Rome", "cheapest gas near me", "what is a good book about bees", "who won the game yesterday", "how do I pick a good tripod", "is my camera the cheapest one",
        "what is concrete used for", "how tall is Mount Hood", "what is the price of gold",
    ],
)  # fmt: skip
def test_left_alone(said):
    assert asked(said) is None


def test_used_and_old_are_heard():
    assert asked(QUESTION).used and not asked("cheapest Orbo approved camera").used
    assert asked("best vintage camera").old and not asked("best camera").old
    assert "2026" not in choosing.query(asked("best vintage camera"), DAY) and "2026" in choosing.query(asked("best camera"), DAY)


# ------------------------------------------------------------------ the cheapest of a list
GUIDE = article(
    "The cheapest Orbo approved cameras",
    "The Kestrel Q70 is the newest one here (around $3,000 used) and a favourite of small crews. It has a Super 35 sensor.",
    "The Kestrel TX3 is full-frame and costs $3,900 new.",
    "The Vela DS7 is an older camera that was discontinued, used bodies go for about $1,300.",
    "The Vela WB1 is a small box that costs $1,999.",
    "The Pocket Zed 4K costs $900 and is not approved.",
    links='<a href="https://partner.orbo.example/cameras">the approved cameras of Orbo</a>',
    day="2026-05-02",
)
SECOND = article("Orbo approved cameras you can afford", "The Vela DS7 rents for $75 per day.", "The Kestrel Q70 is a good first cinema camera.", links='<a href="https://partner.orbo.example/cameras">Orbo cameras</a>', day="2025-05-02")
APPROVED = article("Cameras", "Kestrel: Kestrel Q70, Kestrel TX3", "Vela: Vela DS7, Vela WB1, Vela G55")
OFFERS = {
    "Vela DS7": [("Vela DS7 battery charger", 25), ("Vela DS7 for parts, not working", 200), ("Vela DS7 II body used", 1500), ("Vela DS7 body, used", 700), ("Vela DS7 with lens - used", 950), ("Vela DS7 camera excellent", 1100)],
    "Vela WB1": [("Vela WB1 used", 990), ("Vela WB1 box camera, used", 1100)],
    "Kestrel Q70": [("Kestrel Q70 used", 2700), ("Kestrel Q70 body used", 2900)],
}


def camera_web(**more):
    pages = {"https://guide.example/cheap": GUIDE, "https://second.example/orbo": SECOND, "https://third.example/orbo": article("Orbo approved cameras, a list", "The Kestrel Q70 again."), "https://partner.orbo.example/cameras": APPROVED}
    links = [("The cheapest Orbo approved cameras", "https://guide.example/cheap"), ("Orbo approved cameras you can afford", "https://second.example/orbo"), ("Orbo approved cameras, a list", "https://third.example/orbo")]
    return Web({**pages, **more.pop("pages", {})}, links, more.pop("offers", OFFERS))


def test_the_cheapest_is_picked_by_what_is_asked_for_each_and_not_by_the_one_price_on_a_page():
    web = camera_web()
    got = look(QUESTION, web)
    lead = got.answer.splitlines()[0]
    assert "Vela DS7" in lead and "$700" in lead and "I found" in lead
    assert "I compared" in got.answer and "a cheaper one is possible" in got.answer and "asking prices" in got.answer
    assert "$25" not in got.answer and "$200" not in got.answer and "$75" not in got.answer  # a charger, one in parts, a day's rent
    assert "Pocket Zed" not in got.answer  # not on the list
    assert not web.model.asked  # names, membership and prices were read by the code


def test_with_no_offers_the_prices_on_the_pages_have_to_do_and_say_where_they_are_from():
    got = look(QUESTION, camera_web(offers={}))
    lead = got.answer.splitlines()[0]
    assert "Vela DS7" not in lead or "$1,300" in lead
    assert "guide.example" in got.answer and "2026" in got.answer


def test_one_price_alone_makes_nothing_the_cheapest():
    only = {"https://guide.example/cheap": article("The cheapest Orbo approved camera", "The Kestrel Q70 (around $3,000 used) is one that many like.", "The Vela DS7 was discontinued long ago.", links='<a href="https://partner.orbo.example/cameras">Orbo cameras</a>', day="2026-05-02")}
    got = look(QUESTION, camera_web(pages=only, offers={}))
    assert "only one" in got.answer and "can't say that it is the cheapest" in got.answer


def test_without_a_list_the_pairs_on_the_pages_are_ranked():
    table = "\n".join(f"<div>2027 {name}</div><div>${price:,}</div>" for name, price in (("Orlo Dart", 28995), ("Orlo Tiny", 14985), ("Nimbus Vee", 31385), ("Kestrel Moth", 29990), ("Vela Kolo", 32975), ("Vela Ion", 37500), ("Orlo Van", 44900)))
    links = [("Cheapest electric cars", "https://cars.example/cheapest"), ("Electric cars by price", "https://b.example/electric-cars")]
    web = Web({"https://cars.example/cheapest": article("Cheapest electric cars", table), "https://b.example/electric-cars": article("Electric cars by price", "Charging at home costs $40 a month.")}, links, {})
    web.model.replies = ["2027 Orlo Dart | $28,995\n2027 Orlo Tiny | $14,985\nZebulon Nine | $900"]
    got = look("what's the cheapest electric car", web)
    assert "Orlo Tiny" in got.answer.splitlines()[0] and "$14,985" in got.answer.splitlines()[0]
    assert "Orlo Dart" in got.answer and "Zebulon" not in got.answer  # no page has that one


# ------------------------------------------------------------------ the parts
def test_an_offer_is_for_that_very_thing():
    lines = shop("Vela X7", [("Vela X7 cage", 60), ("Vela X7 Pro", 300), ("Vela X7M2 used", 310), ("Vela X7 used", 800), ("VELA X7 body, excellent", 900), ("Lens for Vela X7 used", 250)])
    got = choosing.offers(lines, "Vela X7", used=True)
    assert (got.low, got.count) == (800, 2)


def test_a_name_is_on_the_list_or_not():
    for name, there in (("Vela DS7", True), ("Pocket Zed 4K", False), ("Nimbus TX3", False), ("Kestrel TX30", False)):
        assert choosing.on_list(name, "Kestrel Q70, Kestrel TX3, Vela DS7, Vela 4K Max") is there


def test_a_detail_stays_with_its_own_thing():
    text = "The Kestrel Q70 has a Super 35 sensor and weighs 1170 g.\nThe Kestrel TX3 is full-frame and weighs 640 g."
    names = ["Kestrel Q70", "Kestrel TX3"]
    assert choosing.own_details("It has a sensor and weighs 1170 g.", ["Kestrel Q70"], names, text)
    assert not choosing.own_details("It is a full-frame camera.", ["Kestrel Q70"], names, text)
    assert not choosing.own_details("It weighs 640 g.", ["Kestrel Q70"], names, text)
    assert choosing.own_details("The 2026 Orlo Rush-E costs $37,795.", ["2026 Orlo Rush-E"], ["2026 Orlo Rush-E"], "The 2026 Orlo Rush-E. Starting price: $37,795")


def test_the_lightest_is_compared_in_one_unit_and_beside_its_own_name():
    page = Source("Tents", "https://t.example/a", "Orlo One weighs 1.2 lbs.\nVela Two weighs 480 g.\nKestrel Tri weighs 900 g.", DAY)

    async def ask(prompt, tokens, plain=False):
        return "Orlo One | 1.2 lbs\nVela Two | 480 g\nKestrel Tri | 100 g"

    answer, _ = asyncio.run(choosing.rank_values(asked("lightest tent"), "lightest tent", [page], ask, "today"))
    assert "Vela Two" in answer.splitlines()[0] and "100 g" not in answer and "I compared the 2" in answer


# ------------------------------------------------------------------ what is worth buying
OLD = article("Zap! matte box review - forum", "The Zap Box is a good budget matte box and priced at $189.", "Posted Mar 8, 2006")
NEW = article("Best budget matte boxes", *["The Orlo Mini matte box is our budget pick at $49 and weighs 120 g.", "The Vela Pro matte box is full of features and costs $210."] * 2, "Any matte box needs rods.", day="2026-10-01")
MORE = article("Matte boxes for small rigs", "We recommend the Orlo Mini as a matte box for beginners.", "A matte box keeps flares away.", day="2026-06-01")
BOXES = [("Zap! matte box review forum", "https://forum.example/threads/zap"), ("Best budget matte boxes", "https://new.example/matte-box"), ("Matte box guide for small rigs", "https://more.example/matte-box")]


def test_a_thread_of_2006_does_not_win_over_a_guide_of_this_year():
    web = Web(dict(zip([u for _, u in BOXES], (OLD, NEW, MORE), strict=True)), BOXES, {})
    web.model.replies = ["The Orlo Mini mat box is a good choice because it costs $49.\n- It weighs 120 g.\n- It has full of features for $210.\n- The Vela Pro costs $210."]
    got = look("What is the good budget cinema mat box?", web)
    assert "Zap" not in web.model.asked[0] and "October 2026" in web.model.asked[0]
    assert "Orlo Mini matte box" in got.answer and "mat box" not in got.answer.replace("matte box", "")  # their word for it
    assert "full of features for $210" not in got.answer and "Vela Pro costs $210" in got.answer
    assert not any("forum" in url for _, url in got.sources)


def test_when_there_are_only_old_pages_it_says_how_old():
    web = Web({BOXES[0][1]: OLD}, BOXES[:1], {})
    web.model.replies = ["The Zap Box is a good choice because it is priced at $189."]
    assert "2006" in look("What is a good budget matte box?", web).answer


def test_an_old_thing_on_purpose_keeps_the_old_pages():
    old = Source("a", "https://forum.example/threads/1", "x", date(2006, 3, 8))
    new = Source("b", "https://new.example/b", "x", date(2026, 3, 8))
    assert choosing.recent([old, new], asked("best vintage camera"), DAY) == ([old, new], "")
    assert choosing.recent([old, new], asked("best camera"), DAY) == ([new], "")


def test_only_words_that_sound_alike_and_that_the_pages_use_are_put_right():
    text = "matte box " * 6 + "camera cage " * 6
    assert choosing.as_written("budget mat box", text) == {"mat box": "matte box"} == {k.replace("map", "mat"): v for k, v in choosing.as_written("budget map box", text).items()}
    assert choosing.as_written("camera cage", text) == {} and choosing.as_written("tool box", text) == {}


# ------------------------------------------------------------------ everything else as before
def test_a_fact_is_still_one_search_and_one_call():
    web = Web({}, [], {}, google="Mount Orbo is the highest mountain of the island, 2,310 m tall. It stands in the north and is climbed in summer by many.")
    web.model.replies = ["Mount Orbo is the tallest mountain, 2,310 m tall."]
    got = look("what is the tallest mountain on the island", web)
    assert "Mount Orbo" in got.answer and len(web.seen) == 1 and len(web.model.asked) == 1


def test_the_lightest_that_a_page_calls_so_is_not_compared_again():
    web = Web({}, [], {}, google="The Orlo One is the lightest tent that is sold today, at 480 g, and it is made by hand in the north.")
    web.model.replies = ["The Orlo One is the lightest tent, at 480 g."]
    assert "Orlo One" in look("what is the lightest tent", web).answer and len(web.seen) == 1


def test_the_wave_before_a_number_becomes_a_word():
    assert lookup.checked_answer("It costs ~$4,000 new and around ~$3,300 used.", "$4,000 $3,300") == "It costs about $4,000 new and about $3,300 used."


@pytest.mark.parametrize("said, memory", [("what is a good budget matte box", False), ("what is the tallest mountain", True)])
def test_what_shops_ask_is_never_said_from_memory(monkeypatch, said, memory):
    from test_hidden_lookup_dec28 import Says, brain, looked_for, session

    looked, model = looked_for(monkeypatch, lookup.Looked(answer="Found it.")), Says("LOOKUP")

    async def go():
        return await session({"page.read"}, []).check_lookup(brain(model), SimpleNamespace(title=said), said)

    asyncio.run(go())
    assert len(looked) == 1 and bool(model.asked) is memory

