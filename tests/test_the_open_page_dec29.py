"""What is asked about the page in front is answered from its whole text (brain/page_asks.py), and forms take what is dictated with
the order (brain/forms.py). 29 December, live: a summary scrolled for 50 s, and "Don't send it" was followed by Return, which sent it."""

import asyncio
import json
import re
from pathlib import Path

import pytest

from test_forms_dec22 import Job
from test_sheet_dec22 import control, text

from tantis import details, instant
from tantis import commands
from tantis.brain import exam, forms, loop, page_asks, point_asks, sources
from tantis.brain.forbidden import return_sends
from tantis.brain.steps import Steps
from tantis.reword import read_by_a_rule

WORDINGS = [json.loads(line) for line in (Path(__file__).parent / "data" / "page_wordings_dec29.jsonl").read_text().splitlines()]
PAGE = [
    "Jump to content", "Log in", "Harbor lanterns", "A harbor lantern is a small lamp that hangs at the end of a pier and shows boats the way in.",
    "The first ones were lit in 1874 in the town of Eastmere, and each of them burned about two liters of oil in a night.",
    "Keepers walked the pier every four hours, because the wind put the flames out more often than anybody liked to admit.",
    "Since 1952 all of them run on electricity, and the last keeper, Ada Fenwick, retired in the same year after 41 years of work.",
]  # fmt: skip


def test_wordings_of_a_local_model():
    def read(said):
        got = page_asks.asked(said)
        return (got.kind, got.what if got.kind == "find" else "") if got else ("none", "")

    assert len(WORDINGS) > 1000 and not [w for w in WORDINGS if read(w["said"]) != (w["is"], w.get("what", ""))]


@pytest.mark.parametrize(
    ("said", "kind", "what"),
    [("summarize this page", "summary", ""), ("Can you summarize this article in three sentences?", "summary", "in three sentences"),
     ("find the word whiskers on this page", "find", "whiskers"), ("find \"annual fee\"", "find", "annual fee"),
     ("according to this article who discovered it", "question", "According to this article who discovered it?")],
)  # fmt: skip
def test_what_it_is(said, kind, what):
    got = page_asks.asked(said)
    assert (got.kind, got.what) == (kind, what) and read_by_a_rule(said)  # else the small model said it again as "summarize this video"


@pytest.mark.parametrize(
    "said",
    ["summarize this video", "summarize this page and put it in a note", "find the word for happy in Spanish", "what does the word ephemeral mean",
     "give me a summary of the French Revolution", "where is the login button on this page", "answer the questions on this page",
     "find the word document I made", "check my email for unread messages", "what's the weather in Boston", "find me the name of this song"],
)  # fmt: skip
def test_what_it_is_not(said):
    assert page_asks.asked(said) is None


class Model:
    brief = True

    def __init__(self, *says):
        self.says, self.asked = list(says), []

    async def stream(self, messages, images=(), max_tokens=0, **_):
        self.asked.append(messages[0].content)
        yield self.says.pop(0)


class Open(Steps):
    """In front is a page with that text."""

    def __init__(self, task, texts, *says, address="https://example.com/lanterns"):
        self.task, self.provider, self.steps_said = task, Model(*says), []
        self.cfg = type("C", (), dict(dry_run=False, guide=False))()

        async def page_text():
            return texts, []

        async def read_page():
            return address

        async def does(what):
            self.steps_said.append(what)

        self.page_text, self._read_page, self._does, self._stopping = page_text, read_page, does, lambda: False


def on_page(task, *says, texts=PAGE, **more):
    p = Open(task, texts, *says, **more)
    return p, asyncio.run(p._about_open_page(1))


def test_a_summary_is_of_the_whole_page_and_checked():
    p, did = on_page("summarize this page", "This text describes harbor lanterns.\n- The first were lit in 1874 in Eastmere.\n- They were invented by Thomas Edison.")
    assert "This page describes harbor lanterns." in did and "1874" in did and "Edison" not in did
    assert "Ada Fenwick" in p.provider.asked[0] and "Log in" not in p.provider.asked[0]


def test_a_question_that_the_page_does_not_answer():
    _, did = on_page("what does this page say about whales", "NONE")
    assert "does not say" in did
    assert on_page("what does it say about whales", "NONE")[1] == ""  # perhaps a picture: it is looked at


def test_a_word_is_found_with_the_search_of_the_app():
    _, did = on_page("find the word keeper on this page")
    assert did.split("\n")[:2] == ["press cmd+f", 'type "keeper"'] and "once" in did
    assert "is not on this page" in on_page("find the word zeppelin on this page")[1]
    assert on_page("find the refund policy on this page", "NONE")[1] == ""  # by eye
    assert "Ada Fenwick" in on_page("find the last person on this page", "Ada Fenwick was the last keeper.")[1]


def test_a_page_without_text_and_a_video_go_the_old_way():
    assert on_page("summarize this page", texts=["Untitled"])[1] == ""
    assert on_page("give me the gist", address="https://www.youtube.com/watch?v=abc")[1] == ""


# ------------------------------------------------------------------ forms
TOLD = "fill out this form. My name is Rowan Hale, my email is rowan@example.com, my favorite vegetable is carrots, I bring my own tools, and I want to join because I like gardening. Don't send it"


def garden(p):
    v = p.values
    names = ["First name", "Last name", "Email", "Favorite vegetable", "Why do you want to join?"]
    out = [x for i, n in enumerate(names) for x in (text(n, 80, 150 + 80 * i), control("AXTextField", n, 80, 176 + 80 * i, 400, value=v.get(n, "")))]
    for i, n in enumerate(["I will bring my own tools", "I agree to the terms"]):
        out.append(control("AXCheckBox", n, 80, 580 + 40 * i, 14, 14, value="1" if v.get(n) else "0"))
    return [*out, control("AXButton", "Send", 80, 700)]


class Garden(Job):
    def pressed(self, hit):
        assert hit["title"] != "Send"
        if hit["role"] == "AXCheckBox":
            self.values[hit["title"]] = "yes"
        else:
            self.focus = hit["title"]


def test_a_form_takes_what_is_dictated_with_the_order():
    assert forms.form_request(TOLD) and forms.split_facts(TOLD)[0] == "fill out this form"
    p = Garden(TOLD, garden, None)
    p.form_details, p.provider = details.said(TOLD), Model("1 | carrots\n2 | I like gardening\n3 | Yes")
    asyncio.run(p.fill())
    assert p.values == {
        "First name": "Rowan", "Last name": "Hale", "Email": "rowan@example.com", "Favorite vegetable": "carrots",
        "Why do you want to join?": "I like gardening", "I will bring my own tools": "yes",
    }  # fmt: skip


def test_only_their_own_words_go_in():
    asked = [("Favorite color", "", []), ("Plot size", "", ["Small", "Medium"]), ("I will bring my own tools", "check", []), ("Social Security number", "", []), ("First name", "", [])]
    got = details.dictated("1 | blue\n2 | Medium\n3 | Yes\n4 | 123456789\n5 | Rowan Hale", "my name is Rowan Hale and I want a medium plot", asked)
    assert got == {1: "Medium", 4: "Rowan"}


def test_return_does_not_send_what_is_not_to_be_sent():
    task, box = "fill this in but don't send it", {"role": "AXTextField", "title": "Last name"}
    assert return_sends(task, {"return"}, box, "Zen", True) == "send"
    assert return_sends(task, {"return"}, {"role": "AXCheckBox", "title": "Tools"}, "Safari", True) == "send"
    assert return_sends("fill this in", {"return"}, box, "Zen", True) is None
    assert return_sends(task, {"return"}, {"role": "AXTextField", "title": "Search or enter address"}, "Zen", True) is None
    assert return_sends(task, {"return"}, {"role": "AXTextArea", "title": ""}, "Zen", True) is None  # a new line
    assert return_sends("write hi to Kit but don't send it", {"return"}, {"role": "AXTextArea", "title": ""}, "Messages", False) == "send"


def test_an_address_of_this_network():
    def opens(said):
        got = instant.match(said, platform="macos", app="Zen")
        return got.text if got is not None and got.kind == "open" else ""

    assert opens("open 127.0.0.1:8790/quiz.html in a new tab") == "http://127.0.0.1:8790/quiz.html" and opens("go to 192.168.1.1") == "http://192.168.1.1"
    assert opens("open localhost:3000") == "http://localhost:3000" and opens("open example.com:8443/x") == "https://example.com:8443/x"
    assert "http" not in opens("open version 2.0.1.4 of the file")


def test_wordings_for_a_form_in_front():
    rows = [json.loads(line) for line in (Path(__file__).parent / "data" / "form_wordings_dec29.jsonl").read_text().splitlines()]
    assert len(rows) > 800 and not [r for r in rows if ("form" if forms.form_request(r["said"]) else "maybe" if forms.may_be_form(r["said"]) else "none") != r["is"]]


def test_a_list_of_facts_fills_only_those_fields():
    said = "name is Hugo Frost, email hugo@example.com, favorite vegetable kale, but don't send it yet"
    p = Garden(said, garden, None)
    p.form_details, p.provider = {"phone": "555 0100"}, Model("1 | kale\n2 | NONE\n3 | No")
    p.cfg.max_turns, p.cfg.max_seconds = 30, 120
    asyncio.run(p.fill())
    assert p.values == {"First name": "Hugo", "Last name": "Frost", "Email": "hugo@example.com", "Favorite vegetable": "kale"}
    assert details.plain_facts("put the name as Jasper Finch and the phone is 555 0145") == {"full name": "Jasper Finch", "phone": "555 0145"}


def test_a_result_is_named_by_its_title_and_not_by_its_address():
    """DuckDuckGo: the address stands over the title, each is a link."""
    def link(name, url, y):
        return dict(role="AXLink", title=name, url=url, x=80, y=y, w=400, h=20)

    got = sources.result_links([
        link("https://www.example.org \u203a technology \u203a lighthouse", "https://www.example.org/technology/lighthouse", 100), link("Lighthouse | History and facts", "https://www.example.org/technology/lighthouse", 124),
        link("https://example.net", "https://example.net/towers", 200), link("DuckDuckGo news", "https://insideduckduckgo.substack.com/", 260), link("Beacons of the north", "https://example.edu/beacons", 300),
    ])  # fmt: skip
    assert [(s.title, s.url) for s in got] == [
        ("Lighthouse | History and facts", "https://www.example.org/technology/lighthouse"), ("example.net", "https://example.net/towers"), ("Beacons of the north", "https://example.edu/beacons"),
    ]  # fmt: skip


def test_every_key_that_is_posted_carries_our_mark():
    """Without it the app takes the key for the user's own hand and stops the task: a report ended when Zen's tabs were shown."""
    for file in (Path(__file__).parent.parent / "src" / "tantis").rglob("*.py"):
        lines = file.read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            if re.search(r"CGEventCreate(?:Keyboard|Mouse|ScrollWheel)Event\(", line) and "probe" not in line:
                assert re.search(r"kCGEventSourceUserData|self\._post\(|self\._tag", "\n".join(lines[i : i + 14])), f"{file.name}:{i + 1}"


@pytest.mark.parametrize(
    ("said", "thing"),
    [("where do I click to choose the plot size", "plot size"), ("what do I press to send this", "send"), ("where do I type my last name", "last name"),
     ("which button sends the form", "send"), ("which menu changes the font size", "font size"), ("where should I go for dinner", None), ("what should I choose", None)],
)  # fmt: skip
def test_where_to_click_is_pointed_at(said, thing):
    got = point_asks.asks(said, "Zen")
    assert (got.thing if got else None) == thing and (got is None or not got.sure)  # tried first; without such a control as before


def test_a_question_how_something_is_done_clicks_nothing():
    """ "What do I press to send this?", and the small model pressed Send."""
    for said in ("what do I press to send this", "how do I send this form", "um, which button do I click to delete it", "how to reset my filters"):
        assert loop._HOW_DO_I.match(said)
    for said in ("send this", "press the button that sends this", "can you click send", "how do I look this up, do it for me", "click what I need to continue"):
        assert not loop._HOW_DO_I.match(said)


def test_all_behind_the_colon_is_for_the_form():
    said = "fill out this form: favorite vegetable is leeks, a small plot, and I want to join because I like gardening"
    assert forms.split_facts(said) == ("fill out this form", said.split(": ")[1]) and forms.form_request(said)


def test_a_said_answer_fits_the_list():
    assert forms.for_the_list("a small plot", "Plot size") == "small" and forms.for_the_list("size medium", "Size") == "medium"
    assert forms.for_the_list("United States", "Country") == "United States" and forms.for_the_list("the size", "Size") == "the size"


def test_a_page_without_questions_is_said_to_have_none():
    """29 December: "answer the questions on this page", on a blog with comments, scrolled on for 90 s."""
    blog = ["A morning at the tide pools", "We found three starfish and far too many crabs.", "Comments", "What a lovely place!", "Next time bring a bucket", "Delete this comment?", "Reply"]
    assert exam.none_here(blog)
    for line in ("Start", "Begin the quiz", "Take attempt 2", "Question 3 of 10", "Next", "1. What do starfish eat?", "The tide is ___ at noon.", "Submit", "Solve for x"):
        assert not exam.none_here([*blog, line]), line


def test_an_answer_that_begins_with_a_heading_keeps_its_lines():
    """29 December, Guide mode: "How to pick the plot size" was all that was shown, the three steps were lost."""
    reply = 'answer ## How to pick the size\n1. Find the "Plot size" menu.\n2. Click the arrow.\n\n3. Select one.\npoint 370 495 "Plot size menu"\n'
    said, spot = commands.parse_all(reply, width=1000, height=1000)
    assert said.args["text"] == '## How to pick the size\n1. Find the "Plot size" menu.\n2. Click the arrow.\n\n3. Select one.' and spot.verb == "point_at"
    said, done = commands.parse_all('answer Here are the steps:\n- one\n- two\ndone "answered"')
    assert said.args["text"] == "Here are the steps:\n- one\n- two" and done.verb == "done"
    assert [c.args["text"] for c in commands.parse_all('answer "Steps:"\nanswer yes')] == ["Steps:", "yes"]
