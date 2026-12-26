"""26 December: the note on the iPhone 18 Pro Max, from the results of that day, with the model's own words of then."""

import asyncio
from datetime import date

from qwenfall.brain import sources
from qwenfall.brain.source_dates import rank
from qwenfall.brain.sources import Source

TODAY, PHONE = date(2026, 12, 26), "new iPhone 18 Pro Max"
SHOP = Source("Buy iPhone 18 Pro and iPhone 18 Pro Max", "https://www.apple.com/shop/buy-iphone/iphone-18-pro/6.9-inch-display-256gb-black-unlocked")
CLEVE = Source("Another rumor claims Apple will change iPhone to cut costs", "https://www.cleveland.com/news/2026/12/another-rumor-claims-apple-will-change-iphone-to-cut-costs.html")
REVIEW = Source("iPhone 18 Pro Max review", "https://a.org/2026/09/20/review", ["The iPhone 18 Pro Max has a 6.9-inch display and the best battery so far."])


def asks(monkeypatch, says):
    seen = []

    async def ask(_provider, prompt, *_a, **_k):
        seen.append(prompt)
        return says

    monkeypatch.setattr(sources, "_ask", ask)
    return seen


def test_what_is_said_of_a_sister_is_not_quoted(monkeypatch):
    said = "Apple will be getting rid of the iPhone 17's sculpted glass back for the upcoming iPhone 18."
    asks(monkeypatch, said)
    text = [said, "The change is said to save money, and it is about the glass at the back of the iPhone 18."]
    assert asyncio.run(sources.quotes_of(None, "x", PHONE, CLEVE, text)) == []
    assert asyncio.run(sources.quotes_of(None, "x", "iPhone 18", CLEVE, text)) == [said]


def test_a_phone_on_sale_is_not_upcoming(monkeypatch):
    seen = asks(monkeypatch, "The upcoming iPhone 18 Pro Max is expected to be big. It has a 6.9-inch display.")
    note = asyncio.run(sources.written_up(None, PHONE, [REVIEW], [SHOP, CLEVE, REVIEW], TODAY))
    assert "upcoming" not in note and "It has a 6.9-inch display." in note
    assert "Today is December 26, 2026" in seen[0] and "is out" in seen[0]


def test_the_review_is_opened_before_the_rumour():
    assert rank([CLEVE, SHOP, REVIEW], TODAY, PHONE)[-1] is CLEVE
