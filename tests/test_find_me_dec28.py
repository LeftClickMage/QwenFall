"""28 December, 23:11: "Can you find me an ARRI microfiber cloth?" No rule read it, so the small model went to Google's front page,
clicked beside its box, typed into nothing, waited twice for results and said "found an ARRI microfiber cloth"."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tantis import files, instant, online
from tantis.act.executor import ExecResult
from tantis.brain.lookup_asks import finds
from tantis.reword import read_by_a_rule
from tantis.websites import searched_from, start_page
from test_brain import _live
from test_hidden_lookup_dec28 import Says, brain, session

TASK = "Can you find me an ARRI microfiber cloth?"
FRONT, FOUND = "https://www.google.com/", "https://www.google.com/search?q=ARRI+microfiber+cloth"
# What the model wrote that night, turn by turn.
THAT_NIGHT = [
    'note "The current screen shows an IMDb page. I need to open a new tab."\npress cmd+t\ntype "https://google.com "\npress return\n',
    'click 432 67 left "search bar in Google"\ntype "ARRI microfiber cloth"\npress return\n',
    'note "The search has been initiated, and the results should appear shortly."\nwait 20\n',
    'note "The results are displayed."\nclick 88 999 left "first search result for ARRI microfiber cloth"\n',
    'done "found an ARRI microfiber cloth"\n',
]


def replay(script, page="https://www.imdb.com/title/tt0000001/", task=TASK, works=True, **cfg):
    """The lines that ran, and the result. The page follows them as the browser did: the typed address opens Google's front
    page, words typed there go nowhere, and only an address opens results."""
    b, provider, _, _ = _live(script, **{"early_done_threshold": None, "verify_done": False, "max_turns": 8, **cfg})
    provider.brief = True
    ran, now = [], [page]
    run = b.executor.execute

    async def execute(cmd, frame):
        ran.append(cmd.as_written)
        if cmd.verb == "type" and "google.com" in cmd.args["text"]:
            now[0] = FRONT
        if cmd.verb == "open" and works:
            now[0] = cmd.args["text"]
            return ExecResult(cmd)
        return await run(cmd, frame)

    async def read():
        return now[0]

    b.executor.execute, b._read_page = execute, read
    return ran, asyncio.run(b.run(task)), provider, now


def test_that_night_ends_on_the_results():
    ran, result, _, now = replay(THAT_NIGHT)
    assert now[0] == FOUND
    assert 'type "ARRI microfiber cloth"' not in ran  # it is searched for, wherever the click went
    assert ran.count("press return") == 1  # the one after the address of Google


def test_done_is_not_believed_on_an_empty_front_page():
    ran, result, provider, now = replay(['done "found an ARRI microfiber cloth"\n', f'open "{FOUND}"\n', 'done "here are the results"\n'], page=FRONT)
    assert now[0] == FOUND and result.status == "done" and result.summary == "here are the results"
    told = provider.calls[1]["messages"][-1].content
    assert "nothing was searched for" in told and 'open "https://www.google.com/search?q=ARRI+microfiber+cloth"' in told


def test_without_turns_left_it_says_that_it_did_not_find_it():
    _, result, _, _ = replay(['done "found an ARRI microfiber cloth"\n'], page=FRONT, max_turns=2)
    assert result.status == "unverified" and result.summary.startswith("I did not find it")


@pytest.mark.parametrize("task", ["Open Google", "go to google.com", "open a new tab with Google"])
def test_the_front_page_itself_can_be_what_was_wanted(task):
    _, result, _, _ = replay(['done "Google is open"\n'], page=FRONT, task=task)
    assert result.status == "done"


def test_an_address_typed_after_a_new_tab_is_typed():
    ran, _, _, _ = replay(['press cmd+t\ntype "arri.com"\npress return\n', 'press cmd+l\ntype "arri cloth"\npress return\n', 'done "x"\n'], page=FRONT, task="Open the ARRI site")
    assert 'type "arri.com"' in ran and 'type "arri cloth"' in ran and ran.count("press return") == 2


@pytest.mark.parametrize(
    "address, is_one",
    [
        (FRONT, True), ("https://www.google.com/webhp?hl=en", True), ("https://duckduckgo.com/?t=ffab", True), ("https://www.bing.com", True),
        (FOUND, False), ("https://duckduckgo.com/?q=cloth", False), ("https://www.google.com/maps", False), ("https://docs.google.com/", False), ("https://mail.google.com/", False), ("https://mail.yahoo.com/", False),
        ("https://www.imdb.com/", False), ("", False),
    ],
)  # fmt: skip
def test_front_pages(address, is_one):
    assert start_page(address) is is_one


def test_the_search_stays_with_its_engine():
    assert searched_from(FRONT, "ARRI cloth") == "https://www.google.com/search?q=ARRI+cloth"
    assert searched_from("https://duckduckgo.com/", "ARRI cloth") == "https://duckduckgo.com/?q=ARRI+cloth"
    assert searched_from("https://www.bing.com/", "ARRI cloth") == "https://www.bing.com/search?q=ARRI+cloth"


# ------------------------------------------------------------------ said, and opened at once
def opened(monkeypatch, said, front="Zen", offline=False):
    async def no():
        return offline

    monkeypatch.setattr(online, "offline", no)
    s, ran = session({"ax.query"}, []), []

    async def run_instant(t, intent, decider=None):
        ran.append(intent.text)

    async def plan(b, t, routine=None, ahead=None, reworded=""):
        ran.append("model")

    s.run_instant, s.plan, s.reword_or_plan, s.exam_or_plan = run_instant, plan, lambda b, t, *a: plan(b, t), lambda b, t, *a: plan(b, t)
    s.state["frontmost_app"] = front
    b = brain(Says("none"))
    b.confirmed = []
    asyncio.run(s.in_its_way(b, SimpleNamespace(title=said, id=1), said, None))
    return ran


def test_find_me_opens_the_results(monkeypatch):
    assert opened(monkeypatch, TASK) == ["https://www.google.com/search?q=ARRI+microfiber+cloth"]
    assert opened(monkeypatch, "find me an ARRI microfiber cloth", front="Notes") == ["https://www.google.com/search?q=ARRI+microfiber+cloth"]


def test_offline_and_in_other_apps_it_is_planned_as_before(monkeypatch):
    assert opened(monkeypatch, TASK, offline=True) == ["model"]
    assert opened(monkeypatch, "find a gradient", front="Blender") == ["model"]


@pytest.mark.parametrize(
    "said",
    [
        "find me the ARRI cloth in my notes", "find a tab that I haven't looked at in a while", "find me a restaurant like the one on this street", "find a window of time for our call",
        "find me a blue one", "find me a", "can you find me an", "find me an ARRI cloth and put it in my notes", "find an email about research", "find me a free time tomorrow",
        "find me a sail jacket S A E L", "find me a good budget microfiber cloth", "find me the cheapest microfiber cloth", "find out who makes ARRI", "find a word on this page", "find me a job",
    ],
)  # fmt: skip
def test_not_one_search(said):
    assert finds(said) is None


def test_a_reason_is_not_searched_for():
    assert finds("find me a rain jacket because I'm going to Seattle") == ("web", "rain jacket")


# About 1,500 wordings by gemma4:26b, those that are read right. The half it was not tuned on: 74% opened (5% before), 3 of 252 others taken.
ROWS = [json.loads(line) for line in (Path(__file__).parent / "data" / "find_wordings_dec28.jsonl").read_text().splitlines()]


def goes_to_the_web(said):
    seen = instant.match(said, platform="macos", app="Zen")
    if seen is not None:
        return seen.kind == "open"
    return finds(said) is not None and not read_by_a_rule(said, lookups=False) and not files.about_files(said)


def test_wordings():
    wrong = [r["said"] for r in ROWS if goes_to_the_web(r["said"]) is not (r["want"] == "find")]
    assert len(ROWS) > 1200 and wrong == []
