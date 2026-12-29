"""29 December, the owner: "why is it going to google.com instead of using the user chosen search engine?" What is on the screen goes to
the engine set in that browser, or to the one that was named; the Hidden Lookup keeps asking Google."""

import asyncio
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from brain_host import as_brain_host
from test_brain import _live, _screen_moves_after_each_action
from test_small_models import DONE

from tantis import activity, engines, instant, search_engine
from tantis.brain import lookup
from tantis.brain.steps import Steps
from tantis.config import Config
from tantis.server.session import Session
from tantis.websites import ENGINES, engine_of, engine_words, google_search, is_results, of_an_engine, picture_search, searched_for, searched_in, start_page, with_engine
from tantis.wordings import without_ums

READ = search_engine.chosen  # conftest.py replaces it, so that no test depends on this Mac
SEALS = google_search("harbor seals & more")


@pytest.mark.parametrize("key", list(ENGINES))
def test_a_search_keeps_its_words_on_every_engine(key):
    page, seen = with_engine(SEALS, key), with_engine(picture_search("harbor seals"), key)
    assert engine_of(page) == engine_of(seen) == key and engine_words(page) == searched_for(page) == "harbor seals & more" and engine_words(seen) == "harbor seals"
    assert is_results(page) and of_an_engine(page) and not start_page(page) and page != seen
    assert searched_in(page) is None  # a way to an answer, as Google's is, and not a shop's own results
    assert with_engine(page, "google") == SEALS and with_engine(seen, "google") == picture_search("harbor seals")
    assert start_page(with_engine("https://www.google.com", key)) and engine_of(with_engine("https://www.google.com", key)) == key


@pytest.mark.parametrize("address", ["https://docs.google.com/document/create", "https://www.google.com/maps?q=cafe", "https://mail.google.com/", "https://www.youtube.com/results?search_query=seals", "https://www.google.com/settings/ads"])
def test_other_addresses_stay(monkeypatch, address):
    monkeypatch.setattr(search_engine, "chosen", lambda b="": "duckduckgo")
    assert search_engine.theirs(address, "open it", "Zen") == address


@pytest.mark.parametrize(
    "said, key",
    [
        ("look up seals on DuckDuckGo", "duckduckgo"), ("search Bing for seals", "bing"), ("google harbor seals", "google"), ("can you google seals", "google"), ("do a google search for seals", "google"),
        ("search for seals with duck duck go please", "duckduckgo"), ("look up seals on google images", "google"),
        ("look up seals", ""), ("find me a Google Pixel 9 case", ""), ("look up google pixel 9", ""), ("write it in Google Docs", ""), ("find a cafe on Google Maps", ""), ("look up reviews on Google Pixel 9", ""), ("look up Google's CEO", ""),
    ],
)  # fmt: skip
def test_the_engine_that_is_named(said, key):
    assert search_engine.named(said) == key


def test_the_wordings_of_a_local_model():
    """By gemma4:26b, 29 December."""
    rows = [json.loads(line) for line in (Path(__file__).parent / "data" / "engine_wordings_dec29.jsonl").read_text().splitlines()]
    assert len(rows) > 1000 and not [r["said"] for r in rows if search_engine.named(without_ums(r["said"])) != r["want"].replace("none", "")]


def opened(monkeypatch, tmp_path, said, engine="duckduckgo", front="Safari"):
    """What a spoken search opens: the address, and what the bubble says."""
    as_brain_host(monkeypatch, "macos")
    asked = []
    monkeypatch.setattr(search_engine, "chosen", lambda b="": asked.append(b) or engine)
    s = Session(Config(provider="fake", decider="fake", data_dir=str(tmp_path)), ws=SimpleNamespace())
    s.platform, s.mode, s.state = "macos", "drive", {"frontmost_app": front}
    s.validate_mode = lambda *_: None
    ran = []

    class Brain:
        timings, confirmed, cfg = [], [], SimpleNamespace(guide=False)
        interrupted = asyncio.Event()

        async def raw(self, lines, browser=""):
            ran.append((lines, browser))
            self.timings = [SimpleNamespace(extra={}) for _ in lines]
            return True

    async def quiet(*_a, **_k):
        pass

    async def frame():
        return SimpleNamespace(width=1280, height=831)

    s.direct_brain = lambda *_: Brain()
    s.emit = s.label = s.publish_tasks = s.fresh = quiet
    s.ring = SimpleNamespace(newest=lambda: SimpleNamespace(width=1280, height=831), wait_first=frame)

    async def run():
        intent = instant.match(said, platform="macos", app=front)
        assert intent is not None and intent.kind == "open", said
        t = s.tasks.add(said, activate=True)
        await s.run_instant(t, intent)

    asyncio.run(run())
    return ran, asked, s.stage_doing


def test_a_spoken_search_opens_in_the_engine_of_that_browser(monkeypatch, tmp_path):
    ran, asked, doing = opened(monkeypatch, tmp_path, "look up harbor seals")
    assert ran == [(['open "https://duckduckgo.com/?q=harbor+seals"'], "Safari")] and asked == ["Safari"] and doing == "Searching DuckDuckGo for harbor seals"
    ran, _, _ = opened(monkeypatch, tmp_path, "look up a photo of harbor seals")
    assert ran[0][0] == ['open "https://duckduckgo.com/?q=harbor+seals&ia=images&iax=images"']


def test_zen_gets_it_typed(monkeypatch, tmp_path):
    ran, asked, _ = opened(monkeypatch, tmp_path, "look up harbor seals", front="Zen")
    assert ran[0][0] == engines.typed_open("Zen", "https://duckduckgo.com/?q=harbor+seals") and asked == ["Zen"]


@pytest.mark.parametrize("said, page", [("google harbor seals", "https://www.google.com/search?q=harbor+seals"), ("look up harbor seals on Bing", "https://www.bing.com/search?q=harbor+seals"), ("search Ecosia for harbor seals", "https://www.ecosia.org/search?q=harbor+seals"), ("go to Google", "https://www.google.com")])
def test_the_named_one_wins(monkeypatch, tmp_path, said, page):
    assert opened(monkeypatch, tmp_path, said)[0][0][0] == [f'open "{page}"']


def ran_by_the_model(monkeypatch, lines, task, engine="duckduckgo", words=""):
    as_brain_host(monkeypatch, "macos")
    monkeypatch.setattr(search_engine, "chosen", lambda b="": engine)
    brain, _, _, _ = _live([*lines, DONE], early_done_threshold=None, verify_done=False, platform="macos")
    brain.frontmost_app, brain.in_their_words = lambda: "Safari", words
    _screen_moves_after_each_action(brain)
    asyncio.run(brain.run(task))
    return [c.args["text"] for c in brain._ran if c.verb == "open"]


def test_the_models_google_becomes_the_users_engine(monkeypatch):
    line = 'open "https://www.google.com/search?q=arri+cloth"\n'
    assert ran_by_the_model(monkeypatch, [line], "is there a cheaper cloth than this one") == ["https://duckduckgo.com/?q=arri+cloth"]
    assert ran_by_the_model(monkeypatch, [line], "is there a cheaper cloth on Google") == ["https://www.google.com/search?q=arri+cloth"]
    assert ran_by_the_model(monkeypatch, ['open "https://docs.google.com/document/create"\n'], "start a document") == ["https://docs.google.com/document/create"]


def test_googles_front_page_is_the_users_too(monkeypatch):
    """29 December, 00:18, "Find me a website selling the nothing ear three": the model opened google.com and typed there."""
    task = "Find me a website selling the nothing ear three."
    assert ran_by_the_model(monkeypatch, ['open "google.com"\ntype "nothing ear three"\n'], task)[0] == "https://duckduckgo.com/"
    assert ran_by_the_model(monkeypatch, ['open "google.com"\n'], "open google and find the nothing ear three")[0] == "google.com"


def test_google_in_the_codes_own_words_is_not_the_users(monkeypatch):
    """ "Look it up" goes on as "Search Google for ..."."""
    line = 'open "https://www.google.com/search?q=dive+watch"\n'
    assert ran_by_the_model(monkeypatch, [line], "Search Google for the first dive watch", words="look it up") == ["https://duckduckgo.com/?q=dive+watch"]
    assert ran_by_the_model(monkeypatch, [line], "Search Google for the first dive watch", words="google the first dive watch") == ["https://www.google.com/search?q=dive+watch"]


def test_the_hidden_lookup_stays_with_google(monkeypatch):
    monkeypatch.setattr(search_engine, "chosen", lambda b="": pytest.fail("asked for the user's engine"))
    asked = []

    async def source(address, *_a, **_k):
        asked.append(address)
        return None

    asyncio.run(lookup._search(source, lookup.GOOGLE, "who runs Portugal"))
    assert asked and all(engine_of(a) == "google" for a in asked)


def test_no_overview_is_waited_for_on_another_engine():
    said = ["Harbor seals rest on rocks and beaches along the coast. " * 8]

    class Page(Steps):
        _stopping = lambda self: False  # noqa: E731

        async def page_text(self):
            return said, []

    async def run():
        page = object.__new__(Page)
        async with asyncio.timeout(1.0):
            return await page._overview_text(google=False), page._results_said

    assert asyncio.run(run()) == ("", tuple(said))


def test_the_bubble_names_the_engine():
    assert activity._to_open("https://duckduckgo.com/?q=harbor+seals") == "Searching DuckDuckGo for harbor seals"
    assert activity._to_open(google_search("harbor seals")) == "Searching Google for harbor seals"


# ---- what is set in the browsers ----------------------------------------------------------------------------------------


def packed(text: str) -> bytes:
    """As Mozilla writes it: here one run of plain letters, and a repeat, which stands for "ab" five times."""
    raw = text.encode()
    n = len(raw)
    head = bytes([min(n, 15) << 4 | 6]) + (b"" if n < 15 else bytes([255] * ((n - 15) // 255) + [(n - 15) % 255]))
    return b"mozLz40\0" + (n + 10).to_bytes(4, "little") + head + raw + b"\x02\x00" + b"\x00"


def test_mozillas_file_is_unpacked():
    assert search_engine.unpacked(packed("x" * 700 + "ab")) == b"x" * 700 + b"ab" * 6
    with pytest.raises(ValueError):
        search_engine.unpacked(b"something else")


def settings(tmp_path, monkeypatch):
    monkeypatch.setattr(search_engine, "_SUPPORT", tmp_path)
    monkeypatch.setattr(search_engine.sys, "platform", "darwin")


def test_the_engine_of_zen(tmp_path, monkeypatch):
    """Of two profiles the one that was used last."""
    settings(tmp_path, monkeypatch)
    for name, key, at in (("old", "bing", 1000), ("new", "ddg", 2000)):
        folder = tmp_path / "zen" / "Profiles" / name
        folder.mkdir(parents=True)
        kept = {"engines": [{"id": "ddg", "_name": "DuckDuckGo"}, {"id": "bing", "_name": "Bing"}], "metaData": {"appDefaultEngineId": "google", "defaultEngineId": key}}
        monkeypatch.setattr(search_engine, "unpacked", lambda data: data)
        (folder / "search.json.mozlz4").write_text(json.dumps(kept))
        (folder / "prefs.js").write_text("")
        os.utime(folder / "prefs.js", (at, at))
    assert READ("Zen") == "duckduckgo"
    assert READ("Firefox") == "google"  # nothing there to be read


def test_the_engine_of_chrome(tmp_path, monkeypatch):
    settings(tmp_path, monkeypatch)
    folder = tmp_path / "Google/Chrome"
    (folder / "Profile 2").mkdir(parents=True)
    (folder / "Local State").write_text(json.dumps({"profile": {"last_used": "Profile 2"}}))
    (folder / "Profile 2" / "Preferences").write_text(json.dumps({"default_search_provider_data": {"template_url_data": {"short_name": "Ecosia", "keyword": "ecosia.org"}}}))
    assert READ("Google Chrome") == "ecosia" and READ("Microsoft Edge") == "google"


def test_elsewhere_it_is_google(monkeypatch):
    monkeypatch.setattr(search_engine.sys, "platform", "linux")
    assert READ("Firefox") == "google"
