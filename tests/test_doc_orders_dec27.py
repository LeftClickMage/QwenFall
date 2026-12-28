"""The second reader of orders for a document (doc_orders.py): other verbs, "an outline for", a reason at the end (27 December)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from tantis import wordings
from tantis.doc_orders import list_restated, restated
from tantis.product_asks import list_ask
from tantis.report_asks import report_ask
from tantis.research_asks import asks
from tantis.reword import read_by_a_rule


@pytest.mark.parametrize(("said", "want"), [
    ("Craft an evaluation of the Tesla Model Y in a Word document.", ("review", "the Tesla Model Y", "Word")),
    ("Can you provide an outline for the iPhone 18 Pro Max?", ("outline", "the iPhone 18 Pro Max", "")),
    ("create an outline for the effects of caffeine on sleep", ("outline", "the effects of caffeine on sleep", "")),
    ("Draft Alaska climate change report", ("report", "Alaska climate change", "")),
    ("so uh like write a history of jazz outline", ("outline", "history of jazz", "")),
    ("um i need like a new outline for coral reefs written", ("outline", "coral reefs", "")),
    ("Write a review about daylight saving time in Word because I need to submit it by tomorrow.", ("review", "daylight saving time", "Word")),
    ("Draft a briefing on the iPhone 18 Pro Max to help me understand the new features.", ("report", "the iPhone 18 Pro Max", "")),
    ("start a new google doc with findings on how vaccines work", ("report", "how vaccines work", "Google Docs")),
    ("Write a new text in a new Google Doc listing the pros and cons of heat pumps.", ("review", "heat pumps", "Google Docs")),
    ("Like, hey, can you write a, uh, Tesla Model Y review in Word?", ("review", "Tesla Model Y", "Word")),
    ("Write a breakdown about black holes in a new Google Doc as I want to share it with my team.", ("report", "black holes", "Google Docs")),
    # the topic keeps its own "to"
    ("write a report on using AI to help students learn", ("report", "using AI to help students learn", "")),
    ("write a report on the meaning of one word", ("report", "the meaning of one word", "")),
])  # fmt: skip
def test_reports_and_their_kin(said, want):
    got = report_ask(said)
    assert got and (got.kind, got.subject, got.into) == want


@pytest.mark.parametrize(("said", "subject", "into"), [
    ("Assemble a dissertation about the James Webb telescope in Word.", "the James Webb telescope", "Word"),
    ("Work up a manuscript about climate change in Alaska in a Word document", "climate change in Alaska", "Word"),
    ("Make a document that is a new literature review about coral reefs.", "coral reefs", ""),
    ("Compose a new paper on how caffeine affects sleep in Word since my assignment is due.", "how caffeine affects sleep", "Word"),
    ("Draft a research paper on the effects of caffeine on sleep inside a new Google Doc as I need to review the data.", "the effects of caffeine on sleep", "Google Docs"),
])  # fmt: skip
def test_papers(said, subject, into):
    got = asks(said)
    assert got and (got.kind, got.subject, got.into) == ("paper", subject, into)


@pytest.mark.parametrize(("said", "subject", "into"), [
    ("Could you please find a list of all Netflix approved cameras on the web and put it in a Word document?", "Netflix approved cameras", "Word"),
    ("find electric cars costing under forty thousand and put them in a document", "electric cars costing under forty thousand", ""),
    ("so, um, find every camera that's Netflix approved on the web and, uh, make a new Google Doc with the list.", "camera that's Netflix approved", "Google Docs"),
    ("List iPhones receiving updates in Word", "iPhones receiving updates", "Word"),
])  # fmt: skip
def test_lists(said, subject, into):
    got = list_ask(said)
    assert got and (got.subject, got.into) == (subject, into)
    assert not read_by_a_rule(said, lists=False)  # no quick look-up comes before it


@pytest.mark.parametrize("said", [
    "give me an outline for a blog post", "sketch a brief outline for the research paper", "write an outline for a short story about a robot", "write a summary of the document in Word", "create an account for Sam in Word",
    "Create an account on Netflix", "prepare a report for the board on sales", "write a report on dolphins and send it to Sam", "put together a report about birds in Word to email to Sam", "craft a performance review in Word",
    "make a list of birthday gift ideas in Notes", "check the groceries in Notes", "Research why bread rises and add it to my notes for later.", "write the main points about inflation in Notes", "get me a journal article on sleep",
    "create a folder called research paper", "make a new folder named Science report", "add a reminder titled Biology outline",
    "read the report about sleep", "open the summary of black holes in Word", "Find several online resources about black holes and provide some direct quotes for my notes.",
])  # fmt: skip
def test_what_it_leaves_alone(said):
    assert not restated(said) and not list_restated(said)


def test_quick():
    nasty = ["make a " + "very " * 70 + "x report", "in a new " * 40 + "word report about x", "find x " + "and put " * 45 + "in Word", "find " + "the list of " * 30 + " in word", "write a report about x in Word " + "because " * 40, "write a report about " + ", " * 180]
    start = time.perf_counter()
    for said in nasty * 5:
        restated(said), list_restated(said)
    assert (time.perf_counter() - start) / 30 < 0.02


@pytest.mark.parametrize(("stem", "verb"), [("produc", "produce"), ("creat", "create"), ("organiz", "organize"), ("prepar", "prepare"), ("find", "find"), ("cut", "cut"), ("putt", "put"), ("mak", "make"), ("giv", "give")])
def test_the_verb_without_ing(stem, verb):
    assert wordings._verb(stem) == verb


def test_gemmas_wordings():
    """Written by gemma4:26b on 27 December. The half "held" was scored once, before any of it was read."""
    data = Path(__file__).parent / "data" / "doc_wordings_dec27.jsonl"
    if not data.exists():
        pytest.skip("not written yet")
    wrong = []
    for row in map(json.loads, data.read_text().splitlines()):
        said, want = row["said"], row["want"]
        paper, report = asks(said), report_ask(said)
        got = "paper" if paper and paper.kind == "paper" else report.kind if report else "list" if list_ask(said) else "none"
        if got != want:
            wrong.append((said, want, got))
    assert not wrong, wrong[:10]
