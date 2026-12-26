"""26 December: a friend asked for places to eat in a town, and the answer was about the whole state: an older message
further up was read from the picture. The newest one is taken word for word from Messages, and the town gets its state."""

import asyncio

import pytest

from qwenfall.brain import look


def bubble(text, y, mine=False):
    return {"role": "AXTextArea", "id": "CKBalloonTextView", "x": 1111 if mine else 929, "y": y, "w": 273, "h": 44, "value": text}


FIELD = {"role": "AXTextField", "id": "messageBodyField", "x": 956, "y": 975, "w": 401, "h": 29}
OLD, NEW = "Can you give me 3 good places to eat in Ohio?", "Can you give me the top 3 places to eat in Lakewood?"


def test_the_newest_message_counts_not_the_older_one():
    assert look.last_message([FIELD, bubble(NEW, 770), bubble("Here are three.", 209, True), bubble(OLD, 69)]) == NEW


def test_all_since_the_users_own_last_message():
    rows = [bubble(OLD, 69), bubble("ok", 209, True), bubble("hey", 700), bubble(NEW, 770), FIELD]
    assert look.last_message(rows) == "hey\n" + NEW


def test_their_last_one_when_the_user_wrote_after_it():
    assert look.last_message([bubble(OLD, 69), bubble(NEW, 770), bubble("One moment", 884, True), FIELD]) == NEW


@pytest.mark.parametrize("rows", [None, [], [bubble(NEW, 770)], [FIELD], [FIELD, bubble("Hi", 700, True)]])
def test_nothing_is_guessed_without_the_list(rows):
    assert look.last_message(rows) == ""


def wants(monkeypatch, says, message, state="Ohio", towns=("Lakewood", "Dayton", "Akron")):
    asked = []

    async def ask(_provider, prompt, frame, *_a, **_k):
        asked.append((prompt, frame))
        if prompt.startswith("Is there a town"):
            return "Yes" if any(f"called {t} in" in prompt or f"called {t.lower()} in" in prompt for t in towns) else "No"
        return says

    monkeypatch.setattr(look, "_ask", ask)
    return asyncio.run(look.what_they_want(None, "picture", "Jordan", message, state)), asked


def test_the_town_gets_its_state(monkeypatch):
    want, asked = wants(monkeypatch, "top 3 places to eat in Lakewood", NEW)
    assert want == "top 3 places to eat in Lakewood, OH"
    assert asked[0][1] is None and NEW in asked[0][0]  # the words, not the picture


@pytest.mark.parametrize(
    "says, message, state, want",
    [
        ("places to eat in Ohio", NEW, "OH", "top 3 places to eat in Lakewood, OH"),  # the town and the number were lost
        ("places to eat in dayton", "places to eat in dayton?", "Ohio", "places to eat in Dayton, OH"),
        ("weather in Akron tomorrow", "weather in Akron tomorrow?", "Ohio", "weather in Akron, OH tomorrow"),
        ("3 hotels in Paris", "3 hotels in Paris?", "Ohio", "3 hotels in Paris"),
        ("tacos near Austin, TX", "tacos near Austin, TX", "Ohio", "tacos near Austin, TX"),
        ("bakeries in Ohio", "bakeries in Ohio", "Ohio", "bakeries in Ohio"),
        ("places to eat in Lakewood Colorado", "places to eat in Lakewood Colorado", "Ohio", "places to eat in Lakewood Colorado"),
        ("top 3 places to eat in Lakewood", NEW, "", "top 3 places to eat in Lakewood"),
        ("none", "ok see you at 5", "Ohio", ""),
    ],
)
def test_what_is_looked_up(monkeypatch, says, message, state, want):
    assert wants(monkeypatch, says, message, state)[0] == want


def test_a_long_message_is_read_with_the_picture_too(monkeypatch):
    assert wants(monkeypatch, "none", "x" * look.CUT)[1][0][1] == "picture"


@pytest.mark.parametrize(
    "said, sent",
    [
        ("Here are the top 3 places to eat in Ohio: A, B and C.", "Here are the top 3 places to eat in Lakewood, OH: A, B and C."),
        ("The top 3 in Lakewood are A, B and C.", "The top 3 in Lakewood are A, B and C."),
        ("Try A, B and C!", "Try A, B and C!"),
    ],
)
def test_the_message_speaks_of_the_town(said, sent):
    assert look.names_the_town(said, "top 3 places to eat in Lakewood, OH") == sent


def test_a_conversation_with_oneself():
    old = "Here are 3 places to eat in Ohio: A, B and C."  # the user's own answer came back on the left, last
    rows = [bubble(OLD, 69), bubble(old, 142), bubble(old, 209, True), bubble(NEW, 770), bubble(old, 816), bubble(old, 884, True), FIELD]
    assert look.last_message(rows) == NEW


def test_a_thank_you_after_the_question():
    assert look.last_message([bubble(NEW, 69), bubble("One moment", 142, True), bubble("thanks", 209), FIELD]) == NEW
