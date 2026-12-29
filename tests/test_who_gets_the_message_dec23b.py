"""23 December 2026: who a message goes to, and that "sent" is said only of what was seen in the message field."""

import asyncio

import pytest

from tantis.audio import utterance
from tantis.brain import steps
from tantis.brain.answers import chat_with, is_their_chat
from tantis.brain.video_asks import video_ask
from tantis.live import local
from tantis.server import session
from test_message_to_a_friend_dec22 import FIELD, LINE, SEARCH, Messages, results
from test_video_asks import Model, run

SAID = "dinner's ready and the soup is hot"


def chats(task, *names, title="Some Airline"):
    page = Messages([SEARCH, FIELD, *results(*names)], title)
    page.task = task
    return page


def nothing_sent(page, said):
    return "I sent nothing" in said and "press return" not in said and not page._held_message and page._chat_find == "over" and not page._in_chat


def at_the_message(value=None, line=LINE, field=None):
    page = Messages([SEARCH, FIELD, *results("Nora Lind")], "Nora Lind")
    page._held_message = line
    page.turn(), page.turn()
    page.shown = [SEARCH, dict(field or FIELD, value=value) if value is not None else FIELD]
    return page


# ------------------------------------------------------- 1: sent only when it was seen
@pytest.mark.parametrize("value", [None, "", "dinner's ready", "something else"])
def test_what_is_not_seen_in_the_field_is_not_sent(value):
    page = at_the_message(value)
    said = page.turn()
    assert said.startswith("say ") and "did not send it" in said and "return" not in said and "Message sent" not in said
    assert not page._in_chat and page.turn() == ""  # the model's own Return is held back as well


def test_a_draft_that_was_there_does_not_go_with_it():
    said = at_the_message("I am so angry with you. " + SAID).turn()
    assert "other words stand in the message field" in said and "return" not in said


@pytest.mark.parametrize(
    ("line", "value"),
    [
        (LINE, "Dinner\u2019s ready and the soup is hot"),
        ('type "\U0001f44d"', "\U0001f44d"),
        (f'type "{"a long story " * 20}"', ("a long story " * 20)[:120]),  # the app lists 120 characters
    ],
)
def test_what_is_seen_is_sent(line, value):
    assert at_the_message(value, line).turn() == 'press return\ndone "Message sent to Nora Lind"'


# ------------------------------------------------------- 2: whose conversation
@pytest.mark.parametrize(
    ("names", "asks"),
    [
        (("Nora Lind", "Nora Jones"), "Nora Lind | Nora Jones"),
        (("Norah Lind",), "only Norah Lind"),
        (("Noralie", "Norah"), "only Noralie | Norah"),
    ],
)
def test_several_or_only_longer_names_and_it_asks(names, asks):
    page = chats("Text Nora that dinner is ready", *names)
    said = page.turn()
    assert asks in said and said.rstrip('"').endswith("?") and nothing_sent(page, said)


@pytest.mark.parametrize(
    ("names", "picked"),
    [
        (("Norah Lind", "Nora Lind"), "Nora Lind"),
        (("Nora Lind", "Nora"), "Nora"),  # called exactly that
        (("Eva Nora", "Nora Lind"), "Nora Lind"),
        (("Nora Lind", "Nora Lind"), "Nora Lind"),
        (("Nora is coming later", "Nora Lind"), "Nora Lind"),  # a message among the results
        (("Nora from work",), "Nora from work"),
        (("Nora \U0001f338",), "Nora \U0001f338"),
    ],
)
def test_one_that_fits_is_clicked(names, picked):
    page = chats("Text Nora that dinner is ready", *names)
    assert page.turn().startswith("click ") and page._chat_pick[0] == picked


def test_dan_is_not_dana():
    page = chats("Text Dan that dinner is ready", "Dana Reed")
    assert "only Dana Reed" in page.turn()
    page = chats("Text Dan that dinner is ready", "Dana Reed", "Dan Cole")
    assert page.turn().startswith("click ") and page._chat_pick[0] == "Dan Cole"


# ------------------------------------------------------- 3: the longer name
@pytest.mark.parametrize(
    ("task", "name"),
    [
        ("Text Nora Happy Birthday", "Nora"),
        ("Text Nora Good Morning", "Nora"),
        ("Text Nora Smith Happy Birthday", "Nora Smith"),
        ("Text Nora Smith Hi", "Nora Smith"),
        ("Text Nora I'm late", "Nora"),
        ("Text Nora Goodman that I am late", "Nora Goodman"),
        ("Text Nora Yes-Man", "Nora Yes-Man"),
    ],
)
def test_the_message_is_no_surname(task, name):
    assert chat_with(task) == "Nora" and steps.search_name(task, "Nora") == name


def again(page, *names):
    """Nobody has the long name: it looks for the first one."""
    first = page.turn()
    assert first.endswith('type "Nora"') and page._chat_short
    page._chat_clicked = False  # that click was on the search field
    page.shown = [SEARCH, FIELD, *results(*names)]
    said = page.turn()
    while "\ntype " in said:  # 28 December: other beginnings of the name are searched before it asks
        page._chat_clicked = False
        page.shown = [SEARCH, FIELD]
        said = page.turn()
    return said


def test_a_longer_name_only_when_somebody_has_it():
    page = chats("Text Nora Smith Dinner Is Ready")
    assert again(page, "Nora Jones", "Nora Smith").startswith("click ") and page._chat_pick[0] == "Nora Smith"
    page = chats("Text Nora Smith that dinner is ready")
    said = again(page, "Nora Jones", "Nora Lind")
    assert "no conversation with Nora Smith, only Nora Jones | Nora Lind" in said and nothing_sent(page, said)
    page = chats("Text Nora Smith that dinner is ready")
    said = again(page)
    assert "no conversation with Nora Smith, so" in said and nothing_sent(page, said)


# ------------------------------------------------------- 4: the open conversation
@pytest.mark.parametrize(
    ("task", "title", "open_"),
    [
        ("Text Nora Smith that dinner is ready", "Nora Jones", False),
        ("Text Nora Smith that dinner is ready", "Nora Smith", True),
        ("Text Nora Smith that dinner is ready", "Nora Ann Smith", True),
        ("Text Nora that dinner is ready", "Nora Jones", True),
        ("Text Nora Happy Birthday", "Nora Jones", True),
    ],
)
def test_the_open_conversation_has_the_whole_name(task, title, open_):
    page = chats(task, title=title)
    page._chat_find, page._chat_clicked = "", True  # the model clicked it
    asyncio.run(page._check_chat(page.frame))
    assert page._in_chat is open_ and (open_ or page._held_message == LINE)


def test_a_middle_name():
    assert is_their_chat("Jordan Reed", "Jordan Miles Reed") and not is_their_chat("Jordan Reed", "Jordan Jones")


# ------------------------------------------------------- 5: a group
def test_a_group_that_there_is_not():
    page = chats("Text Nora and Jordan that dinner is ready", "Nora, Jordan & Sam", "Nora Lind")
    said = page.turn()
    assert "no conversation with both Nora and Jordan" in said and nothing_sent(page, said)
    page = chats("Text Nora and Jordan that dinner is ready", "Nora, Jordan & Sam", "Nora & Jordan")
    assert page.turn().startswith("click ") and page._chat_pick[0] == "Nora & Jordan"


# ------------------------------------------------------- 7: one list of stop words
def test_the_same_stop_words_everywhere():
    assert session.is_stop is utterance.is_stop is local.is_stop


# ------------------------------------------------------- 6: "... and send it to Nora"
@pytest.mark.parametrize(
    ("task", "who"),
    [
        ("Summarize this video and send it to Nora", "Nora"),
        ("Summarize this video, then text it to Nora Lind please", "Nora Lind"),
        ("Summarize this video and message Nora the summary", "Nora"),
        ("sum up this video and email it to my boss", "your boss"),
        ("Send Nora a summary of this video", "Nora"),
        ("Send a summary of this video to Nora", "Nora"),
        ("What is this video about and tell Nora", "Nora"),
        ("Summarize this video", ""),
        ("Summarize this video and send it to me", ""),
        ("What does he say and send to his friend in this video?", ""),
        ("Skip to the part where he packs it and sends it to Nora", ""),
    ],
)
def test_who_was_to_get_the_summary(task, who):
    asked = video_ask(task)
    assert asked.sends == who and (not who or "Nora" not in asked.question)


@pytest.mark.parametrize("how", [dict(ask="row"), dict(), dict(has_transcript=False)])
def test_what_is_not_sent_is_said(how):
    end, page = run("Summarize this video and send it to Nora", Model("It is about words."), **how)
    assert "I did not send it to Nora." in end + page.ran[-2]
    end, page = run("Summarize this video", Model("It is about words."), **how)
    assert "not send" not in end + page.ran[-2]


def test_a_note_is_written_and_the_rest_is_said():
    end, _ = run("Summarize this video and put it in a note and send it to Nora", Model("The Title"), ask="row")
    assert end == 'done "Saved in a new note. I did not send it to Nora."'
