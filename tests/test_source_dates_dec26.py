"""26 December: a note on the "new iPhone 18 Pro Max", which was on sale, called it "upcoming". Its sources were two days old, and
rumours about the iPhone 18, 18e and Air 2."""

import time
from datetime import date
from types import SimpleNamespace

import pytest

from qwenfall.brain.source_dates import better_query, changes, is_rumour, other_model, out_since, prompt_note, published, rank, stale_words

TODAY = date(2026, 12, 26)
PHONE = "new iPhone 18 Pro Max"


def src(title, url, *quotes, **more):
    return SimpleNamespace(title=title, url=url, quotes=list(quotes), **more)


# The addresses are those of that search.
MAC = src("Leak Shows iPhone 18, 18e, and Air 2 Designs", "https://www.macrumors.com/2026/12/24/leak-shows-iphone-18-18e-and-air-2-designs/")
ARENA = src("These are the iPhone 18, iPhone 18e and iPhone Air 2 dummy units", "https://www.phonearena.com/news/iphone-18-iphone-18e-iphone-air-2-dummy-unit_id185771")
CHECK = src("Final Apple iPhone 18, iPhone 18e and iPhone Air 2 designs shown in group photo", "https://www.notebookcheck.net/Final-Apple-iPhone-18-iPhone-18e-and-iPhone-Air-2-designs-shown-in-group-photo.1488343.0.html",
            "The successor to the first super-thin iPhone is expected to get some much-needed upgrades, including a 48-megapixel ultrawide camera and a larger battery.")  # fmt: skip
SHOP = src("Buy iPhone 18 Pro and iPhone 18 Pro Max", "https://www.apple.com/shop/buy-iphone/iphone-18-pro/6.9-inch-display-256gb-black-unlocked")
CLEVE = src("Another rumor claims Apple will change iPhone to cut costs", "https://www.cleveland.com/news/2026/12/another-rumor-claims-apple-will-change-iphone-to-cut-costs.html",
            "Apple will be getting rid of the iPhone 17's sculpted glass back for the upcoming iPhone 18. Instead, a thin sheet of glass will be used.")  # fmt: skip
NOTE = "The upcoming iPhone 18 Pro Max is expected to feature significant upgrades like a 48-megapixel ultrawide camera and a larger battery."


@pytest.mark.parametrize(("texts", "day"), [
    (["Menu", "Leak Shows New Phones", "Thursday December 24, 2026 8:05 am PST by Alex Reed", "A photo shows..."], (2026, 12, 24)),
    (["Title", "By Alex Reed", "Published Dec. 22, 2026, 9:14 a.m."], (2026, 12, 22)),
    (["Title", "Published: March 3, 2026", "Updated: December 1, 2026"], (2026, 12, 1)),
    (["Title", "Last updated on 4 November 2025"], (2025, 11, 4)),
    (["Title", "Published on", "June 9, 2025", "by", "Alex Reed"], (2025, 6, 9)),
    (["Title", "3 days ago"], (2026, 12, 23)),
    (["Title", "Alex Reed", "5 hours ago"], (2026, 12, 26)),
    (["Title", "2 weeks ago · 4 min read"], (2026, 12, 12)),
    (["Title", "Yesterday at 9:15 AM"], (2026, 12, 25)),
    (["Title", "2026-10-02"], (2026, 10, 2)),
    (["Title", "09/18/2026"], (2026, 9, 18)),
    (["Title", "18.09.2026, 14:30"], (2026, 9, 18)),
    (["Title", "Posted 1st of May 2024"], (2024, 5, 1)),
    (["Title", "Dec 28"], (2025, 12, 28)),
    (["Saturday, December 26, 2026", "The Daily", "Title", "By Alex Reed | Oct. 3, 2026"], (2026, 10, 3)),
])  # fmt: skip
def test_the_date_of_an_article(texts, day):
    assert published(texts, TODAY) == date(*day)


@pytest.mark.parametrize("texts", [
    ["Title", "On September 9, 2026, the company showed four phones at its event."],
    ["Title", "The phone was released on", "September 18, 2026", "and sold out within a day."],
    ["Title", "Release date", "September 18, 2026"],
    ["Title", "The law took effect", "July 1, 2026"],
    ["Title", "Released: September 18, 2026"],
    ["Title", "It comes out on March 3, 2027"],
    ["Title", "Published March 3, 2031"],
    ["Title", "She was born on May 1, 1980."],
    ["Title", "\u00a9 January 1, 2026 The Daily"],
    ["Title", "The battery lasts for 2 days, and that was all a year ago people wanted."],
    [], ["Title"],
])  # fmt: skip
def test_a_date_that_is_about_something_else(texts):
    assert published(texts, TODAY) is None


@pytest.mark.parametrize(("url", "day"), [
    (MAC.url, (2026, 12, 24)), (CLEVE.url, (2026, 12, 1)), ("https://a.org/technology/2025/sep/09/new-phone", (2025, 9, 9)), ("https://a.org/story-2026-03-04", (2026, 3, 4)),
    ("https://a.org/news/20260304/x", (2026, 3, 4)), (CHECK.url, None), (ARENA.url, None), ("https://a.org/2031/01/01/x", None), ("https://a.org/item/12026/13/9", None),
])  # fmt: skip
def test_the_date_in_an_address(url, day):
    assert published([], TODAY, url) == (date(*day) if day else None)


def test_which_date_goes_first():
    assert published([], TODAY, snippet="Nov 3, 2026 \u2014 A photo shows the phone.") == date(2026, 11, 3)
    assert published([], TODAY, snippet="A phone from Nov 3, 2026 on.") is None
    assert published(["Title", "Updated December 20, 2026"], TODAY, "https://a.org/2026/03/04/x") == date(2026, 12, 20)
    assert published(["Title", "December 22, 2026"], TODAY, CLEVE.url) == date(2026, 12, 22)
    assert published(["Title", "Related", "Published March 3, 2020"], TODAY, "https://a.org/2026/03/04/x") == date(2026, 3, 4)
    assert published(["T", "Published May 4, 2026", *["text"] * 20, "Another article", "Published December 20, 2026"], TODAY) == date(2026, 5, 4)


@pytest.mark.parametrize("text", [
    CHECK.quotes[0], CLEVE.quotes[0], CLEVE.title, MAC.title, "The phone will reportedly cost more.", "Everything we know so far about the console", "Leaked renders of the watch",
    "What to expect from the event", "Prices are widely expected to rise", "According to a well-known tipster",
])  # fmt: skip
def test_a_rumour(text):
    assert is_rumour(text)


@pytest.mark.parametrize("text", [
    "The phone starts at $1,199 and has a 6.9-inch display.", "Some users say that the bottle leaks if it is not upright.", "Oil leaked from the tank.", "Plants turn light into sugar.", "The patient said to her doctor that it hurt.",
])  # fmt: skip
def test_no_rumour(text):
    assert not is_rumour(text)


@pytest.mark.parametrize(("text", "other"), [
    (MAC.title, True), (ARENA.title, True), (CHECK.title, True), (CLEVE.quotes[0], True), ("iPhone 17 Pro Max review", True),
    (SHOP.title, False), ("iPhone 18 Pro and Pro Max: what is new", False), ("iPhone 18 Pro review", False), ("The iPhone 18, 18e and 18 Pro Max", False), ("Apple's new phones", False), ("", False),
])  # fmt: skip
def test_a_sister_is_not_the_thing(text, other):
    assert other_model(text, PHONE) is other


def test_a_thing_without_a_model_has_no_sisters():
    assert not other_model("World War 1 began in 1914", "World War 2") and not other_model("iPhone 18e", "phones")
    assert other_model("Galaxy S26 review", "Galaxy S26 Ultra") and not other_model("Galaxy S26 Ultra review", "Galaxy S26 Ultra") and other_model("iPhone Air 2 leak", PHONE)
    assert other_model("iPhone 18e announced", "iPhone 18") and not other_model("iPhone 18 announced", "iPhone 18")


def test_that_it_is_out():
    assert out_since(SHOP, TODAY, PHONE) == TODAY
    assert out_since(src("iPhone 18 Pro Max", "https://a.org/x", "The iPhone 18 Pro Max was released on September 18, 2026."), TODAY, PHONE) == date(2026, 9, 18)
    assert out_since(src("iPhone 18 Pro Max review", "https://a.org/x"), TODAY, PHONE) == TODAY
    for s in (MAC, ARENA, CHECK, CLEVE, src("Buy iPhone 18e", "https://a.org/shop/iphone-18e"), src("iPhone 18 Pro Max", "https://a.org/shop/x", "Pre-order now"),
              src("iPhone 18 Pro Max", "https://a.org/x", "It is expected to be released on September 18, 2026.")):  # fmt: skip
        assert out_since(s, TODAY, PHONE) is None


def test_the_thing_itself_goes_before_rumours_of_others():
    """The order in which they were opened that day; the shop came fifth, and its page was not used."""
    news = src("iPhone 18 Pro Max review: a big phone", "https://a.org/2026/09/20/iphone-18-pro-max-review")
    old = src("iPhone 18 Pro Max: all rumours", "https://b.org/2026/03/02/iphone-18-pro-max-rumors")
    got = rank([MAC, ARENA, old, CHECK, SHOP, CLEVE, news], TODAY, PHONE)
    assert got[:2] == [news, SHOP] and got[2:4] == [CLEVE, old] and set(map(id, got[4:])) == {id(MAC), id(ARENA), id(CHECK)}


def test_newer_goes_first_only_where_it_matters():
    a, b, c = src("One", "https://a.org/2019/01/01/x"), src("Two", "https://b.org/x"), src("Three", "https://c.org/2026/12/01/x")
    assert rank([a, b, c], TODAY, "latest inflation numbers") == [c, b, a]
    assert rank([a, b, c], TODAY, "photosynthesis") == [a, b, c]
    assert rank([a, b, c], TODAY, "Jane Doe", current=True) == [c, b, a]
    leak = src("Phone 19 leak shows design", "https://d.org/2026/12/20/x")
    assert rank([c, leak], TODAY, "upcoming Phone 19 rumors")[0] is leak


@pytest.mark.parametrize("subject", [PHONE, "iOS 26", "Python 3.15", "the CEO of the company", "tariffs", "world cup", "2026 election", "latest news on Mars", "Windows 12", "Galaxy S26 Ultra", "iPhone"])
def test_what_changes(subject):
    assert changes(subject, TODAY)


@pytest.mark.parametrize("subject", ["photosynthesis", "camera aperture", "Newton's second law", "World War 2", "Apollo 11", "the 2008 financial crisis", "New York", "alternating current", "history of laws in Rome", "vitamin 12", "Great Depression", "law school", "Formula 1"])
def test_what_stays(subject):
    assert not changes(subject, TODAY) and better_query(subject, TODAY) == ""


@pytest.mark.parametrize(("subject", "more"), [
    (PHONE, "specs release date"), ("iPhone 18 Pro Max battery", ""), ("iPhone 19 Pro rumors", ""), ("upcoming iPhone 19", ""), ("tariffs", "2026"), ("latest tariffs", ""), ("2026 election", ""),
])  # fmt: skip
def test_what_is_added_to_the_search(subject, more):
    assert better_query(subject, TODAY) == more


def test_in_january_the_year_is_left_out():
    assert better_query("tariffs", date(2027, 1, 9)) == "latest"


def test_what_the_writer_is_told():
    said = prompt_note([CHECK, SHOP, CLEVE], TODAY, "iPhone 18 Pro Max")
    assert said.startswith("Today is December 26, 2026.") and "iPhone 18 Pro Max is out (apple.com). Never call it upcoming" in said
    assert "notebookcheck.net: date not known (not about iPhone 18 Pro Max itself" in said and "cleveland.com: December 1, 2026 (rumours" in said
    said = prompt_note([src("Phone review", "https://a.org/x", "The phone was released on September 18, 2026.")], TODAY)
    assert "the subject is out, since September 18, 2026" in said
    said = prompt_note([src("The phone is expected to be big", "https://a.org/2026/03/02/x")], TODAY)
    assert "March 2, 2026 (rumours and expectations)" in said and "of which month" in said and "is out," not in said.split("If a newer")[0]


def test_the_note_of_that_day():
    assert stale_words(NOTE, [CHECK, SHOP, CLEVE], TODAY, PHONE) == ["upcoming", "is expected to"]
    assert stale_words("The iPhone 18 Pro Max has a 6.9-inch display.", [SHOP], TODAY, PHONE) == []
    # Right as it is: the sister has not come out.
    assert stale_words("The upcoming iPhone 18e is expected to be cheaper.", [SHOP, MAC], TODAY, PHONE) == []


@pytest.mark.parametrize(("text", "found"), [
    ("It will be released on September 18, 2026.", True), ("It is expected in fall 2025.", True), ("It is expected to launch in September 2026.", True), ("It is expected to launch in spring 2027.", False),
    ("In March 2026, reports said that it is expected to launch in September 2026.", False), ("It will be released on March 3, 2027.", False), ("It is expected to be big.", False),
])  # fmt: skip
def test_the_calendar_says_otherwise(text, found):
    assert bool(stale_words(text, [src("Phone", "https://a.org/2026/12/01/x")], TODAY)) is found


def test_nobody_has_said_so_for_a_year():
    assert stale_words("It is expected to be big.", [src("Phone", "https://a.org/2024/12/01/x")], TODAY) == ["is expected to"]
    assert stale_words("It is expected to be big.", [src("Phone", "https://a.org/2024/12/01/x"), src("Phone", "https://b.org/x")], TODAY) == []


def test_long_texts_take_no_time():
    began = time.monotonic()
    for text in ("a " * 40000, "is widely " * 9000, "18 pro " * 9000, "published " * 9000, "by " * 20000, "December " * 9000):
        published([text, text[:160]], TODAY, snippet=text), is_rumour(text), other_model(text, PHONE), stale_words(text, [src("a", "https://a.org/x", text)], TODAY, PHONE)
    assert time.monotonic() - began < 3
