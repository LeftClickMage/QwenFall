"""What the model on this Mac answers from memory (brain/known.py), and which questions are general ones (brain/lookup_asks.py)."""

import asyncio
from datetime import date
from types import SimpleNamespace

import pytest
from test_hidden_lookup_dec28 import Says

from tantis.brain import known, lookup_asks
from tantis.server.looking import Looking

DAY = date(2026, 12, 28)


def ask(question, model, **kw):
    return asyncio.run(known.answer(model, question, DAY, **kw))


def test_a_fact_is_told_by_the_small_model_and_a_way_by_the_large_one(monkeypatch):
    async def steady(*a):
        return False

    monkeypatch.setattr(known, "wavers", steady)
    small, large = Says("Canberra is the capital."), Says("Gather tinder first.\n* Clear the ground.\n2. Light the tinder.")

    async def writer():
        return large

    assert ask("what is the capital of Australia", small, writer=writer) == "Canberra is the capital." and not large.asked
    assert ask("how do I make a fire", small, writer=writer) == "Gather tinder first.\n- Clear the ground.\n- Light the tinder." and len(small.asked) == 2
    ask("why is the sky blue", small, writer=writer)
    ask("how do you say thank you in Japanese", small, writer=writer)
    assert len(large.asked) == 1 and known.SHAPE_WHY in small.asked[2] and known.SHAPE_FACT in small.asked[3]


@pytest.mark.parametrize("said", ["LOOKUP", "I am not sure. LOOKUP", "", "It costs $349.", "Call 555-123-4567 to ask.", "The newest is version 4.2.1."])
def test_it_stops_itself_before_it_is_wrong(said):
    assert ask("how much is the Orlo camera", Says(said)) == ""


def test_what_the_large_model_does_not_know_the_small_one_is_not_asked():
    small = Says("First press the red key.")

    async def writer():
        return Says("LOOKUP")

    assert ask("how do I descale an Orlo kettle", small, writer=writer) == "" and not small.asked

    async def broken():
        raise OSError("no memory")

    assert ask("how do I descale a kettle", small, writer=broken) == "First press the red key."


@pytest.mark.parametrize(
    "said",
    ["how do I make a fire", "why is the sky blue", "why do we have seasons", "what are the three branches of the US government", "how many bones are in the human body",
     "how do I freeze the top row in Excel", "who is the author of Hamlet", "what was the first video game", "tell me how many calories are in an apple"],
)  # fmt: skip
def test_general_questions(said):
    assert lookup_asks.may_ask_model(said)


@pytest.mark.parametrize(
    "said",
    ["How many people liked this clip because I want to know if it is worth watching?", "What's on the left-hand side?", "How much is it?", "How does it work?", "What is the like count?",
     "Which tab is currently active?", "What are the requirements for this role", "Would it be possible to move this to the left half?", "show me the pricing section", "What's written up in the top left?",
     "Is the video playing?", "What are the main points?", "When did you apply?", "Were you other than honorably discharged?", "Tell me every app this YouTuber talks about.", "How much?",
     "what does the right side of the screen say", "who is the author of this", "Check Helium for me.", "What is the deadline for this application"],
)  # fmt: skip
def test_what_is_in_front_of_the_user_is_no_general_question(said):
    """All of these passed for general knowledge in the first version, and would have gone to a search engine."""
    assert not lookup_asks.may_ask_model(said)


@pytest.mark.parametrize("said", ["look up the password note", "could you find out the total number of likes displayed", "find out when the window for registration closes"])
def test_not_every_look_up_is_for_the_web(said):
    assert not lookup_asks.asked(said)


class Sits(Looking):
    """As much of a session as answering needs."""

    def __init__(self, model, history=()):
        self.b = SimpleNamespace(provider=model, said=[], answer=None, cfg=SimpleNamespace(guide=False, dry_run=False))
        self.capabilities, self.local, self.target_app, self.mode, self.telemetry = {"page.read"}, False, "", "drive", None
        self.cfg, self.history, self.told, self.searched = None, list(history), [], []

    def form_waits(self):
        return False

    async def emit(self, kind, **kw):
        self.told.append((kind, kw))

    async def doing(self, words):
        pass

    async def hidden_lookup(self, b, question, *, steps=False):
        self.searched.append(question)

    def go(self, said):
        return asyncio.run(self.check_lookup(self.b, SimpleNamespace(title=said), said))


def test_a_sure_answer_ends_the_request_and_nothing_is_opened():
    s = Sits(Says("Canberra", "The capital of Australia is Canberra.", "Canberra"))
    task, result = s.go("what is the capital of Australia")
    assert result.summary == "The capital of Australia is Canberra." and s.b.answer == result.summary and not s.searched
    assert [k for k, _ in s.told] == ["say"]


def test_when_it_gives_up_after_all_it_is_looked_up():
    s = Sits(Says("sure", "LOOKUP"))
    s.go("what is the capital of Orlo")
    assert s.searched == ["what is the capital of Orlo"]


def test_a_question_that_points_back_keeps_the_way_that_knows_the_conversation():
    s = Sits(Says("sure", "He was tired."), history=[("who wrote Hamlet", "Shakespeare")])
    task, result = s.go("why did Hamlet's author write it")
    assert result is None and not s.told


def test_shopping_is_compared_on_a_page_unless_it_is_to_be_looked_up():
    assert not lookup_asks.asked("search the web for cheap car rentals")
    assert lookup_asks.asked("look up cheap flights to Tokyo") and lookup_asks.asked("search the web for how cheap flights are found")


def test_a_fact_that_wavers_is_not_told():
    """On a server that does not tell how likely an answer is: asked again instead."""
    same = Says("Benjamin Harrison", "The 23rd president was Benjamin Harrison.", "Benjamin Harrison")
    assert ask("who was the 23rd president of the united states", same) and len(same.asked) == 1 + known.TIMES
    guessed = Says("Franklin Pierce", "The 23rd president was Franklin Pierce.", "Franklin Pierce", "Warren G. Harding", "Franklin Pierce")
    assert ask("who was the 23rd president of the united states", guessed) == "" and len(guessed.asked) == 4  # stops at the first that differs
    silent = Says("", "The capital of Australia is Canberra.", "")
    assert ask("what is the capital of Australia", silent)  # no reply in time is no doubt
    once = Says("An adjective describes a noun.")
    assert ask("what is an adjective", once) and len(once.asked) == 1


def test_only_the_copy_that_is_asked_again_is_warm():
    seen = []

    class Warm(Says):
        temperature = None

        async def stream(self, messages, **kw):
            seen.append(self.temperature)
            yield "Canberra"

    model = Warm("")
    assert ask("what is the capital of Australia", model) == "Canberra"
    assert model.temperature is None and seen == [None, None, 1.0, 1.0, 1.0, 1.0]


@pytest.mark.parametrize(
    "question, short, full, same",
    [
        ("who was the first emperor of china", "Qin Shihuang", "The first emperor of China was Qin Shi Huang.", True),
        ("who wrote the brothers karamazov", "Dostoevsky", "It was written by Fyodor Dostoyevsky.", True),
        ("who wrote one hundred years of solitude", "Gabriel Garcia Marquez", "Gabriel García Márquez wrote it.", True),
        ("how many hearts does an octopus have", "Three", "An octopus has 3 hearts.", True),
        ("how tall is mount everest", "29,035 feet", "It is about 8,848.86 meters high.", True),
        ("how many grams are in an ounce", "28.3495", "There are about 28.35 grams in an ounce.", True),
        ("what is the capital of kazakhstan", "Astana </think> Nur-Sultan", "The capital is Astana.", True),
        ("what year did the titanic sink", "1911", "The Titanic sank in 1912.", False),
        ("how many squares are on a chess board", "204", "There are 203 squares.", False),
        ("what is the deepest lake in the united states", "Lake Superior", "Lake Itasca is the deepest lake.", False),
        ("what is the longest river in europe", "Volga River", "The Danube is the longest river in Europe.", False),
    ],
)
def test_two_answers_are_held_against_each_other(question, short, full, same):
    assert known.one_answer(question) and known.agrees(short, full, question) is same


def test_only_one_answer_can_be_compared():
    for q in ("what is an adjective", "what does photosynthesis mean", "what is the difference between weather and climate", "why do cats purr", "what causes thunder", "what is the meaning of irony"):
        assert not known.one_answer(q), q
    for q in ("what is the boiling point of water", "when did the war end", "which state has the most counties", "what year did it sink", "what is the capital of Peru"):
        assert known.one_answer(q), q


def test_buttons_of_a_shirt_and_moons_that_are_still_being_found():
    assert lookup_asks.may_ask_model("how do I sew on a button") and lookup_asks.may_ask_model("how do I fix a coat button")
    assert not lookup_asks.may_ask_model("where is the button")
    assert lookup_asks.current("how many moons does Saturn have") and not lookup_asks.current("how many moons does the earth have")
