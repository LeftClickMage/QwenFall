"""Hidden Lookup: the weather of the days to come (brain/forecast.py), and which model writes a how-to. Pages are made up."""

import asyncio
import time
from datetime import date

import pytest

from tantis.brain import forecast, lookup
from test_hidden_lookup_dec28 import DAY, Says, google, pages, run

CARD = "<html><body><div>Search Results</div><div>Springfield, IL 62701 / Weather</div><div>Monday Heavy rain High: 44°F Low: 40°F</div><div>Google Weather</div><div>10 day weather forecast for Baltimore</div></body></html>"
AT = "https://forecast.weather.gov/MapClick.php?CityName=Springfield&state=IL&lat=1&lon=2"
DAYS = [("Overnight", "Rain."), ("Monday", "Rain. High near 44."), ("Monday Night", "Cloudy, with a low around 40."), ("Tuesday", "Partly sunny, with a high near 45."),
        ("Tuesday Night", "Mostly cloudy, with a low around 39."), ("Wednesday", "Sunny, with a high near 41."), ("Saturday", "Snow likely, with a high near 30."), ("Sunday", "Sunny, with a high near 28.")]  # fmt: skip
NWS = "<html><body><h2>Detailed Forecast</h2>" + "".join(f"<div><b>{d}</b></div><div>{s}</div>" for d, s in DAYS) + "<h2>Additional Forecasts</h2></body></html>"


def test_tomorrow_is_read_from_the_weather_service_for_the_towns_zip_code():
    asked = []

    async def fetch(url):
        asked.append(url)
        return NWS, AT, "ok"

    source, _ = pages((CARD, "https://www.google.com/search?q=x"))
    model = Says("Tomorrow, Tuesday, will be partly sunny in Springfield with a high near 45.")
    got = run("what's the weather tomorrow", source, model, fetch=fetch)
    assert asked == [forecast.URL + "62701"] and got.sources == [("National Weather Service", AT)]
    assert "high near 45" in got.answer
    assert "Tuesday: Partly sunny" in model.asked[0] and "Wednesday" not in model.asked[0] and "Baltimore" not in model.asked[0]


@pytest.mark.parametrize(
    "asks, days",
    [
        ("what's the weather tomorrow", {"Tuesday", "Tuesday Night"}),
        ("will it rain the day after tomorrow", {"Wednesday"}),
        ("weather this weekend", {"Saturday", "Sunday"}),
        ("is it going to snow on Saturday", {"Saturday"}),
        ("what's the forecast for this week", {d for d, _ in DAYS if d != "Overnight"}),
    ],
)
def test_only_the_days_that_were_asked_for(asks, days):
    rows = forecast.text(NWS, AT, asks, DAY).splitlines()
    assert rows[0] == "Forecast for Springfield (National Weather Service)" and {r.split(":")[0] for r in rows[1:]} == days


def test_today_and_other_questions_do_not_go_there():
    assert not any(map(forecast.wanted, ("whats the weather today", "who plays tomorrow", "what's on this weekend", "is it cold outside")))
    assert not forecast.place(["Mayor | City of Springfield", "Springfield, IL"])  # no degrees: no weather card
    assert forecast.text("<html><body>No such place</body></html>", AT, "weather tomorrow", date(2026, 12, 28)) == ""


def test_the_larger_model_writes_a_how_to_and_the_small_one_a_fact():
    small, large = Says("To brew cold coffee, let coarse grounds rest in cold water for 18 hours."), Says("Mix coarse grounds with cold water at 1 to 8 and let it rest for 18 hours.")

    async def writer():
        return large

    source, _ = pages((google(), "https://www.google.com/search?q=x"))
    assert "1 to 8" in run("how to make cold brew", source, small, writer=writer).answer and not small.asked
    source, _ = pages((google(), "https://www.google.com/search?q=x"))
    run("what is the ratio for cold brew", source, small, writer=writer)
    assert len(large.asked) == 1 and small.asked


@pytest.mark.parametrize("how", ["none", "breaks", "says nothing"])
def test_without_the_larger_model_the_small_one_writes(how):
    async def writer():
        if how == "breaks":
            raise OSError("no memory")
        return Says("") if how == "says nothing" else None

    source, _ = pages((google(), "https://www.google.com/search?q=x"))
    got = run("how to make cold brew", source, Says("Let coarse grounds rest in cold water for 18 hours."), writer=writer)
    assert "18 hours" in got.answer and lookup.CAREFUL_S > lookup.WRITE_S


GUIDE = "<html><head><title>Blur a face</title></head><body>" + "".join(f"<p>{t}</p>" for t in ("To blur a face in the editor, open the Color page and add a Circle window over the face.", "Track the face with the tracker, then raise the blur in the Blur palette until the face cannot be known.")) * 6 + "</body></html>"
VIDEOS = '<html><body><div>Search Results</div><a href="https://clips.example.org/a"><h3><div>Track and Blur Key Mixer Tutorial</div></h3></a><div>Learn how to blur a face in the editor.</div></body></html>'
WRITTEN = '<html><body><a href="https://guides.example.org/blur"><h2>How to blur a face in the editor</h2></a><div>A written guide.</div></body></html>'


def blur(large, small, guide=True):
    async def writer():
        return large

    async def fetch(url):
        return (GUIDE, url, "ok") if guide and "guides" in url else ("", url, "no")

    asked = []

    async def source(url):
        asked.append(url)
        return (WRITTEN if "duckduckgo" in url else VIDEOS), url

    return run("how do I blur a face in the editor", source, small, writer=writer, fetch=fetch, steps=True), asked


def test_with_only_videos_one_more_search_finds_a_written_guide():
    large = Says("1. Open the Color page.\n2. Add a Circle window over the face.\n3. Raise the blur in the Blur palette.")
    got, asked = blur(large, Says("1. Go to the Blur Key Mixer."))
    assert [url.split("/")[2] for url in asked if "q=" in url] == ["www.google.com", "duckduckgo.com"]
    assert len(got.steps) == 3 and got.sources[0][1] == "https://guides.example.org/blur" and len(large.asked) == 2


def test_an_honest_none_is_not_overruled_by_the_small_model():
    small = Says("1. Go to the Blur Key Mixer.")
    got, asked = blur(Says("NONE"), small, guide=False)
    assert not got and got.why == "nothing found" and not small.asked and len([u for u in asked if "q=" in u]) == 2


def test_a_slow_second_page_is_not_waited_for(monkeypatch):
    monkeypatch.setattr(lookup, "SECOND_S", 0.05)
    text = "<html><body>" + "".join(f"<p>Descale the kettle with vinegar and water, step number {i}, and rinse it well.</p>" for i in range(12)) + "</body></html>"

    async def fetch(url):
        await asyncio.sleep(0 if "fast" in url else 5)
        return text, url, "ok"

    began = time.monotonic()
    got = asyncio.run(lookup.read_sources("how to descale a kettle", [("Slow", "https://slow.example"), ("Fast", "https://fast.example")], fetch, 4.0))
    assert [g[1] for g in got] == ["https://fast.example"] and time.monotonic() - began < 2


@pytest.mark.parametrize(
    "said, more",
    [("look up why my dishwasher is loud", True), ("can you look up symptoms of strep throat", True), ("look up the history of jazz", True), ("look up what the symptoms of the flu are", True), ("look up black holes", True),
     ("look up how to make a fire", False), ("look up who the mayor of Detroit is", False), ("look up the price of eggs", False), ("how tall is the tower", False), ("why is my dishwasher loud", False)],
)  # fmt: skip
def test_a_matter_that_is_looked_up_is_told_in_some_lines(said, more):
    assert lookup.wants_more(said) is more


def test_look_up_is_not_part_of_the_search():
    source, seen = pages((google(), "https://www.google.com/search?q=x"))
    run("can you look up how to make cold brew", source, Says("Let coarse grounds rest in cold water for 18 hours."))
    assert seen[0].endswith("q=how+to+make+cold+brew")


def test_the_last_step_is_what_was_asked_for():
    known = "Open the Review tab. Click Track Changes. Windows: Ctrl+Shift+E."
    assert lookup.checked_steps("1. Click the Review tab.\n2. Click Track Changes or press Cmd+Shift+E.", known) == ["Click the Review tab.", "Click Track Changes"]
    assert lookup.checked_steps("1. Click the Review tab.\n2. Press Cmd+Shift+E.", known) == []
    assert lookup.checked_steps("1. Press Cmd+9.\n2. Click the Review tab.\n3. Click Track Changes.", known) == ["Click the Review tab.", "Click Track Changes."]


def test_a_key_that_was_a_picture_leaves_a_hole():
    assert lookup.whole("Apply scale with > Scale. Then switch to Edit Mode. Choose File > Export.") == "Then switch to Edit Mode. Choose File > Export."
    assert lookup.checked_steps("1. Apply scale with > Scale.\n2. Switch to Edit Mode.\n3. Go to Edit > Undo History.", "Scale Edit Mode Undo History") == ["Switch to Edit Mode.", "Go to Edit > Undo History."]
