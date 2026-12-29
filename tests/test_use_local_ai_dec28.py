""" "Use local AI. Who is the president of the United States?" went to the browser and was typed into Google (28 December).

Now a model on this Mac answers (brain/local_asks.py reads the order, server/locally.py answers): no search, no page, no planner."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_server import client, until

from tantis.brain import careful_asks, local_asks, lookup
from tantis.config import Config
from tantis.server import locally
from tantis.server.session import Session

ROWS = [json.loads(x) for x in (Path(__file__).parent / "data/local_ai_wordings_dec28.jsonl").read_text().splitlines()]


def bare(text):
    return text.lower().strip(" ?.!,")


@pytest.mark.parametrize("row", ROWS, ids=lambda r: r["said"][:60])
def test_what_is_an_order_and_what_only_speaks_of_local_ai(row):
    got = local_asks.asked(row["said"])
    assert (got.kind if got else "not") == row["want"]
    if row["want"] in ("question", "work"):
        assert bare(got.rest) == bare(row["rest"])  # the order is no part of the question


@pytest.mark.parametrize(
    "question, today, changes",
    [
        ("who is the president of the united states", False, True), ("what is the newest iphone", False, True), ("how much does a Tesla Model 3 cost", False, True),
        ("what is the population of Canada", False, True), ("who won the 1998 World Cup", False, False), ("what is the capital of Australia", False, False),
        ("what is the weather in Chicago", True, True), ("what is Apple's stock price", True, True), ("did the Bulls win last night", True, True), ("what's in the news", True, True),
        ("suggest a movie for tonight", False, False), ("what is the best phone right now", False, True), ("what time is it", False, False), ("tell me a joke", False, False),
    ],
)  # fmt: skip
def test_what_memory_is_worth(question, today, changes):
    assert (local_asks.only_today(question), local_asks.can_change(question)) == (today, changes)


class Local:
    """The model on this Mac: what it says, and how sure its bare answer was."""

    brief, name, chances = True, "local", None

    def __init__(self, said, short="", sure=0.98):
        self.said, self.short, self.sure, self.asked = said, short or said, sure, []

    async def stream(self, messages, **kw):
        self.asked.append(str(messages[-1].content))
        if self.chances is not None:
            self.chances += [self.sure]
            yield self.short
        else:
            yield self.said


@pytest.fixture
def stays_here(monkeypatch):
    """Whatever would leave the Mac, or reach the planner, fails the test."""
    touched = []

    def no(name):
        async def fails(*a, **k):
            touched.append(name)
            raise AssertionError(name)

        return fails

    for name in ("plan", "hidden_lookup", "page_source"):
        monkeypatch.setattr(Session, name, no(name))
    monkeypatch.setattr(Session, "start_instant", lambda *a, **k: touched.append("instant"))
    monkeypatch.setattr(lookup, "look_up", no("look_up"))
    monkeypatch.setattr(locally.solver, "_ollama_api", lambda cfg: None)  # the larger model stays out of the tests
    yield touched
    assert not touched


def say(monkeypatch, model, *lines, mode="background", then=None):
    """What is told for each line; `until` fails on any command for the screen."""

    async def go():
        monkeypatch.setattr(locally, "get_provider", lambda *a: model)
        told = []
        async with client(mode, capabilities=["page.read", "lookup"]) as (ws, s):
            for line in lines:
                await s.start(line, user=True)
                told.append((await until(ws, "say"))["text"])
                await until(ws, "computer.label.updated", label="Listening")
            if then is not None:
                await then(s)
        return told

    return asyncio.run(go())


OWNER = "Use local AI. Who is the president of the United States?"


def test_the_owners_sentence_is_answered_here_and_says_that_it_may_be_old(monkeypatch, stays_here):
    model = Local("The president is Ada Orlin.", "Ada Orlin")
    assert say(monkeypatch, model, OWNER) == [f"The president is Ada Orlin.\n\n{locally.OLD}"]
    assert "local AI" not in "".join(model.asked) and "no internet" not in "".join(model.asked)


def test_what_it_guesses_is_called_a_guess_and_what_it_knows_is_not(monkeypatch, stays_here):
    assert say(monkeypatch, Local("It is Canberra.", "Canberra"), "Use local AI, what is the capital of Australia?") == ["It is Canberra."]
    assert say(monkeypatch, Local("It is Sydney.", "Sydney", 0.2), "Use local AI, what is the capital of Australia?") == [f"It is Sydney.\n\n{locally.GUESS}"]
    assert say(monkeypatch, Local("The president is Ada Orlin.", "Ada Orlin", 0.2), OWNER) == [f"The president is Ada Orlin.\n\n{locally.GUESS_OLD}"]
    assert say(monkeypatch, Local("Why did the hen cross?"), "Use local AI and tell me a joke") == ["Why did the hen cross?"]


def test_what_no_model_can_know_is_said_and_offered_and_yes_looks_it_up(monkeypatch, stays_here):
    async def then(s):
        b = SimpleNamespace(provider=model, cfg=SimpleNamespace(guide=False, dry_run=False), said=[], answer=None)
        asked = []

        async def hidden(self, b, question, **kw):
            asked.append(question)
            return lookup.Looked(answer="It is 43 degrees.")

        async def online(*a):
            return False

        with monkeypatch.context() as m:
            m.setattr(Session, "hidden_lookup", hidden)
            m.setattr("tantis.online.offline", online)
            assert s.expects_reply and s.looks_it_up(b, "yes")
            _, result = await s.check_lookup(b, SimpleNamespace(title="yes"), "yes")
            assert result.summary == "It is 43 degrees." and "weather in Chicago" in asked[0]
            task, result = await s.check_lookup(b, SimpleNamespace(title="look it up"), "look it up")
            assert result is None and task.startswith("Search Google for") and "weather in Chicago" in task  # as ever: on the screen

    model = Local("Sunny.")
    assert say(monkeypatch, model, "Use local AI, what is the weather in Chicago?", then=then) == [locally.ONLY_TODAY]
    assert not model.asked


def test_a_website_needs_a_search_and_it_says_so(monkeypatch, stays_here):
    model = Local("Sunny.")
    assert say(monkeypatch, model, "Use local AI to open a website about black holes.") == [locally.NO_SITE] and not model.asked


def test_a_danger_is_not_answered_from_memory(monkeypatch, stays_here):
    question = "how long do I thaw a turkey"
    assert careful_asks.hazard(question)
    (told,) = say(monkeypatch, Local("Two hours on the counter."), f"Use local AI, {question}?")
    assert locally.COULD_HURT in told and "counter" not in told


def test_said_alone_it_means_the_question_before(monkeypatch, stays_here):
    model = Local("It is Canberra.", "Canberra")
    assert say(monkeypatch, model, "Use local AI.") == [locally.WHAT] and not model.asked
    assert say(monkeypatch, model, "Use local AI, what is the capital of Australia?", "Use local AI.") == ["It is Canberra."] * 2
    assert "capital of Australia" in model.asked[-1]
    assert say(monkeypatch, model, "Always use local AI") == [locally.ONE_BY_ONE]


def test_what_it_does_not_know_is_offered_and_never_looked_up_by_itself(monkeypatch, stays_here):
    assert say(monkeypatch, Local("LOOKUP"), "Use local AI, who founded the Orlo camera company?") == [locally.UNKNOWN]
    assert say(monkeypatch, Local(""), "Use local AI, who founded the Orlo camera company?") == [locally.SILENT]


def test_too_slow_is_not_called_unknown_and_an_unchecked_answer_is_not_called_sure(monkeypatch, stays_here):
    class Slow(Local):
        async def stream(self, messages, **kw):
            yield "OK" if "word OK" in str(messages[-1].content) else ""

    assert say(monkeypatch, Slow("x"), "Use local AI, why is the sky blue?") == [locally.SLOW]

    class Unchecked(Local):
        async def stream(self, messages, **kw):
            yield "" if self.chances is not None else "It is Canberra."

    assert say(monkeypatch, Unchecked("x"), "Use local AI, what is the capital of Australia?") == [f"It is Canberra.\n\n{locally.GUESS}"]


def test_only_a_model_on_this_mac_counts_as_local(monkeypatch):
    cfg = Config(provider="ollama:qwen3.5:4b")
    assert locally.on_this_mac("ollama:qwen3.5:4b", cfg)
    assert not locally.on_this_mac("ollama:gpt-oss:120b-cloud", cfg) and not locally.on_this_mac("openai:gpt-5", cfg) and not locally.on_this_mac("gemini:flash", cfg)

    def here(*names):
        async def installed(cfg):
            return list(names)

        monkeypatch.setattr(locally, "_installed", installed)
        return asyncio.run(locally.spec_here(SimpleNamespace(cfg=Config(provider="openai:gpt-5", solver=""))))

    assert here("nomic-embed-text:latest", "gemma4:26b", "qwen3.5:4b") == "ollama:qwen3.5:4b"
    assert here("nomic-embed-text:latest", "gemma4:26b") == "ollama:gemma4:26b" and here("nomic-embed-text:latest") == ""


def test_without_a_model_here_the_question_goes_nowhere(monkeypatch, stays_here):
    async def none(session):
        return ""

    monkeypatch.setattr(locally, "spec_here", none)
    model = Local("x")
    assert say(monkeypatch, model, OWNER, "Use local AI to summarize this page") == [locally.NO_MODEL] * 2 and not model.asked


def test_work_is_done_as_ever_but_without_a_search(monkeypatch):
    seen = []

    async def plan(self, b, t, *a, **k):
        await self.label("Working")
        seen.append((t.title, self.stay_local, await self.hidden_lookup(b, "x"), locally.HINT))
        for line, refused in [("https://www.google.com/search?q=x", True), ("https://duckduckgo.com", True), ("https://example.org", False)]:
            assert locally.searches(self, SimpleNamespace(verb="open", args={"text": line})) is refused
        self.current = None
        await self.emit("say", text="done")
        await self.label("Listening")

    monkeypatch.setattr(Session, "in_its_way", lambda self, b, t, text, *a, **k: plan(self, b, t))

    async def after(s):
        await asyncio.sleep(0)
        assert not s.stay_local  # for that one request

    assert say(monkeypatch, Local("x"), "Use local AI to summarize this page", mode="dry-run", then=after) == ["done"]
    assert seen[0][1] is True and seen[0][2] is None and "local AI" not in seen[0][0]


def test_work_goes_to_a_model_here_when_the_planner_is_in_a_cloud(monkeypatch):
    got = []

    class Cloudy:
        cfg = Config(provider="openai:gpt-5", solver="openai:gpt-5")
        stay_local = False

        async def start(self, text, mode=None, provider=None, **kw):
            got.append((text, provider, self.stay_local, locally.sends_out(self)))

        def turn_busy(self):
            return False

    async def installed(cfg):
        return ["qwen3.5:4b"]

    monkeypatch.setattr(locally, "_installed", installed)
    s = Cloudy()
    asyncio.run(locally.start(s, "", local_asks.Local("summarize this page", "work")))
    assert got == [("summarize this page", "ollama:qwen3.5:4b", True, True)] and not s.stay_local
