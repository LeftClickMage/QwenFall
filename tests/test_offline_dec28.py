"""Without the internet nothing is looked up, and a fact is checked with one short question (28 December)."""

import asyncio
from types import SimpleNamespace

import pytest
from test_hidden_lookup_dec28 import Says
from test_known_dec28 import Sits, ask

from tantis import online
from tantis.brain import careful_asks, known
from tantis.brain.lookup import Looked
from tantis.brain.point_session import Pointer
from tantis.config import Config
from tantis.providers.openai_compatible import OpenAICompatibleProvider


class Tells(Says):
    """A server that says how likely each piece of a bare answer was."""

    chances = None

    def __init__(self, sure, *replies):
        super().__init__(*replies)
        self.sure = sure

    async def stream(self, messages, **kw):
        if self.chances is not None:
            self.chances += [0.99, self.sure]
        async for text in super().stream(messages, **kw):
            yield text


@pytest.fixture
def no_internet(monkeypatch):
    async def yes(*a):
        return True

    monkeypatch.setattr("tantis.online.offline", yes)


def test_a_fact_it_knows_takes_two_short_calls():
    model = Tells(0.98, "Benjamin Harrison", "The 23rd president was Benjamin Harrison.")
    assert ask("who was the 23rd president of the united states", model) == "The 23rd president was Benjamin Harrison."
    assert len(model.asked) == 2 and model.chances is None


def test_a_guess_is_not_even_written_out():
    model = Tells(0.13, "Franklin Pierce", "The 23rd president was Franklin Pierce.")
    assert ask("who was the 23rd president of the united states", model) == "" and len(model.asked) == 1


def test_a_sentence_that_says_something_else_is_not_told():
    model = Tells(0.9, "Lake Superior", "The deepest lake is Lake Itasca.")
    assert ask("what is the deepest lake in the united states", model) == ""


def test_a_fact_is_not_asked_about_before():
    s = Sits(Tells(0.98, "Canberra", "The capital is Canberra."))
    s.go("what is the capital of Australia")
    assert len(s.b.provider.asked) == 2 and s.b.answer == "The capital is Canberra."


def test_the_chances_come_from_the_stream(monkeypatch):
    sent = {}

    async def events(url, *, payload, **kw):
        sent.update(payload)
        yield {"choices": [{"delta": {"content": "Can"}, "logprobs": {"content": [{"token": "Can", "logprob": 0.0}]}}]}
        yield {"choices": [{"delta": {"content": "berra"}, "logprobs": {"content": [{"token": "berra", "logprob": -0.6931471805599453}]}}]}
        yield {"choices": [{"delta": {"content": ""}}]}

    monkeypatch.setattr("tantis.providers.openai_compatible.sse_json", events)
    model = OpenAICompatibleProvider("qwen3.5:4b", None, "http://localhost:11434/v1", vendor="ollama")
    short, sure = asyncio.run(known.bare(model, "what is the capital of Australia"))
    assert short == "Canberra" and sure == pytest.approx(0.5) and sent["logprobs"] is True
    assert "logprobs" not in model.payload([], [], 10)  # only the copy asks for them


# ------------------------------------------------------------------ no internet
@pytest.mark.parametrize("said", ["look up how to brew cold coffee", "who is the prime minister of Canada", "how do I freeze the top row in Excel"])
def test_nothing_is_looked_up_and_the_answer_says_so(no_internet, said):
    s = Sits(Says("sure", "Let it rest in the cold.") if "Excel" not in said else Says("Let it rest in the cold."))
    s._larger = lambda b, soon=False: _none()
    _, result = s.go(said)
    assert not s.searched and result.summary.endswith((known.OFFLINE, known.UNSURE)) and not any(kw.get("lookup") for _, kw in s.told)


class _none:
    async def __aenter__(self):
        return None

    async def __aexit__(self, *a):
        return False


def test_a_guess_is_called_one(no_internet):
    s = Sits(Tells(0.13, "Franklin Pierce", "The 23rd president was Franklin Pierce."))
    _, result = s.go("who was the 23rd president of the united states")
    assert result.summary.endswith(known.UNSURE)


@pytest.mark.parametrize("said", ["whats the weather today", "look up the news", "what time does the library close", "what's the score of the game", "how much does a ticket cost right now"])
def test_what_only_today_knows_is_not_made_up(no_internet, said):
    s = Sits(Says("Sunny, 75 degrees."))
    _, result = s.go(said)
    assert result.summary == known.ONLY_ONLINE and not s.searched and not s.b.provider.asked


def test_these_have_an_answer_in_memory():
    for q in ("how many hours are in a week", "who is the president of France", "how do I get down from a ladder", "what is the capital of Peru", "what is the most abundant gas"):
        assert not known.only_online(q), q


def test_where_a_wrong_step_hurts_memory_says_nothing(no_internet):
    s = Sits(Says("Carry the pan outside."))
    for said in ("how do I put out a grease fire", "look up how to put out a grease fire"):
        _, result = s.go(said)
        assert result.summary == f"{careful_asks.CALL}\n\n{careful_asks.NOT_FROM_MEMORY}" and not s.b.provider.asked


def test_a_sure_answer_from_memory_is_as_ever(no_internet):
    s = Sits(Tells(0.98, "Canberra", "The capital is Canberra."))
    assert s.go("what is the capital of Australia")[1].summary == "The capital is Canberra."


def test_steps_to_point_at_come_from_memory_and_say_so():
    s = Sits(Says("1. Open the View menu.\n2. Choose Freeze Top Row."))
    s._larger = lambda b, soon=False: _none()
    looked = asyncio.run(s.steps_from_memory(s.b, "how do I freeze the top row in Excel"))
    assert looked.steps == ["Open the View menu.", "Choose Freeze Top Row."] and looked.why == "offline"

    async def read(question):
        return looked

    pointer = Pointer.__new__(Pointer)
    pointer.sources = ""
    steps, _ = asyncio.run(pointer.steps_for(SimpleNamespace(app="Quill", thing="zorp", words="how do I zorp in Quill"), "Quill", read))
    assert len(steps) == 2 and known.OFFLINE in pointer.sources
    s = Sits(Says("LOOKUP"))
    s._larger = lambda b, soon=False: _none()
    assert not asyncio.run(s.steps_from_memory(s.b, "how do I zorp")) and Looked(why="offline").why == "offline"


REAL = online.offline  # before the tests' stand-in


def test_no_network_is_told_at_once_and_a_dead_line_soon(monkeypatch):
    asked = []

    async def dead(host):
        asked.append(host)
        await asyncio.sleep(60)

    async def refused(host):
        raise OSError("no such host")

    async def there(host):
        if host == online.SITES[0]:
            raise OSError("blocked")
        return True

    monkeypatch.setattr(online, "getproxies", dict)
    monkeypatch.setattr(online, "_answers", dead)
    monkeypatch.setattr(online, "no_network", lambda: True)
    assert asyncio.run(REAL()) and not asked
    monkeypatch.setattr(online, "no_network", lambda: False)
    assert asyncio.run(REAL(0.05)) and len(asked) == 2
    monkeypatch.setattr(online, "_answers", refused)
    assert asyncio.run(REAL())
    monkeypatch.setattr(online, "_answers", there)  # one of the two is enough
    assert not asyncio.run(REAL())
    monkeypatch.setattr(online, "_answers", refused)
    monkeypatch.setattr(online, "getproxies", lambda: {"https": "http://proxy.example:3128"})
    assert not asyncio.run(REAL())


def test_a_document_says_at_once_that_it_needs_the_internet(no_internet):
    from tantis.brain import research_paper
    from tantis.server.session import Session

    s = Session.__new__(Session)
    s.target_app, s.cfg = "", Config()
    b = SimpleNamespace(cfg=SimpleNamespace(guide=False, dry_run=False), provider=Says(""))
    with pytest.raises(research_paper.PaperError, match="no internet connection"):
        asyncio.run(s.check_paper(b, "write a report about black holes in Word"))
