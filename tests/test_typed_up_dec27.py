"""What is written goes into a document: "write a summary of black holes", "type up an essay about cats", "research it and type it up".
Being asked for it is still an answer, and a text is typed right there when a document is open in front (27 December)."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from tantis.brain.writing import document_request
from tantis.report_asks import ReportAsk, report_ask
from tantis.research_asks import asks, said_in_full
from tantis.server import session as ses
from test_note_followup_dec26 import FakeProvider, talk


@pytest.mark.parametrize(("said", "kind", "subject", "into"), [
    ("write a summary of black holes", "summary", "black holes", ""),
    ("type up a summary of black holes", "summary", "black holes", ""),
    ("put together an overview of the Marshall Plan", "summary", "the Marshall Plan", ""),
    ("can you write me a short recap of the moon landing", "summary", "the moon landing", ""),
    ("write a review of the Sony FX3", "review", "the Sony FX3", ""),
    ("write a document about the Silk Road", "report", "the Silk Road", ""),
    ("type up something about the history of chess", "report", "the history of chess", ""),
    ("research black holes and type it up", "report", "black holes", ""),
    ("research tardigrades and type up what you find", "report", "tardigrades", ""),
    ("research solar panels and then write a summary", "summary", "solar panels", ""),
    ("research black holes and type it up in Word", "report", "black holes", "Word"),
    ("look up the Great Barrier Reef and type it up", "report", "the Great Barrier Reef", ""),
    ("look into cold brew and type it up in Word", "report", "cold brew", "Word"),
])  # fmt: skip
def test_a_document_from_web_pages(said, kind, subject, into):
    assert report_ask(said) == ReportAsk(kind, subject, into)


@pytest.mark.parametrize("said", [
    "give me a summary of black holes", "summarize black holes", "what is a black hole", "tell me about black holes", "sum it up",
    "give me a quick rundown on Docker", "I need a summary of the Krebs cycle", "write a one sentence summary of black holes",
    "write a summary of this video", "write a summary of this page", "write a summary of Sam's email", "write a summary of what you just said",
    "make a breakdown of my expenses", "write a summary of the budget", "write a Google review for my dentist", "write a review on amazon saying it was late",
    "write a review of the new Thai restaurant", "research black holes", "research black holes and tell me what you find", "research frogs and type it up in Notes",
    "research black holes and type it up and send it to Sam", "research this and type it here", "write a note that says buy milk",
])  # fmt: skip
def test_an_answer_or_something_else(said):
    assert report_ask(said) is None and document_request(said) is None


@pytest.mark.parametrize(("said", "asked", "length", "into"), [
    ("write an essay about cats", "an essay about cats", 250, ""),
    ("type up an essay about cats", "an essay about cats", 250, ""),
    ("write me a poem about rain", "a poem about rain", 80, ""),
    ("type up a letter to my landlord about the heating", "a letter to my landlord about the heating", 150, ""),
    ("type up a resignation letter", "a resignation letter", 150, ""),
    ("write a five paragraph essay about the water cycle", "an essay about the water cycle", 450, ""),
    ("write a 300 word story about a dog", "a story about a dog", 300, ""),
    ("write an essay about the French Revolution in Word", "an essay about the French Revolution", 250, "Word"),
    ("um write me like a poem about coffee", "a poem about coffee", 80, ""),
    ("write an essay about the message of The Great Gatsby", "an essay about the message of The Great Gatsby", 250, ""),
])  # fmt: skip
def test_a_text_of_its_own(said, asked, length, into):
    got = document_request(said)
    assert got and (got.asked, got.length, got.into) == (asked, length, into)


@pytest.mark.parametrize("said", [
    "type an essay about cats", "write an essay here about cats", "write a poem in this note about rain", "write an essay in Notes",
    "give me a poem about autumn", "tell me a story about a dragon", "write a paragraph about cats", "write a poem", "write an essay about this",
    "write an essay for this assignment", "write a letter to Sam and email it to him", "write a story on Instagram", "write an email to my boss",
    "write a letter to Sam with photos of all the watches and prices", "make the essay longer", "write a 5000 word essay about cats",
])  # fmt: skip
def test_no_text_of_its_own(said):
    assert document_request(said) is None


def test_the_topic_is_kept_when_it_was_only_pointed_at():
    ask = asks("research this and type it up")
    assert ask.here and ask.written == "report"
    again = asks(said_in_full(ask, "black holes"))
    assert (again.subject, again.written) == ("black holes", "report")


# ------------------------------------------------------------------ in the session
def check(said, front=None, focus=None, **more):
    state = {"frontmost_app": front, **({"ax_focus": {"role": focus}} if focus else {})}
    s = SimpleNamespace(state=state, target_app=more.get("target"), platform="macos")
    b = SimpleNamespace(cfg=SimpleNamespace(guide=False, dry_run=False), provider=SimpleNamespace(brief=True))
    return ses.Session.check_writing(s, b, said)


def test_typed_right_there_when_a_document_is_in_front():
    assert check("type up an essay about cats") and check("type up an essay about cats", front="Safari")
    assert not check("type up an essay about cats", front="Notes")
    assert not check("type up an essay about cats", front="Safari", focus="AXTextArea")
    assert not check("write an essay about cats in Word", front="Microsoft Word")
    assert check("write an essay about cats", front="Notes")  # "write" without "here" was never typed there
    assert not check("write an essay about cats", target="Safari")


def test_written_and_put_into_a_document(monkeypatch):
    placed, said = [], []

    async def write(provider, what, words):
        return "Cats sleep a lot.\n\nThey also purr."

    async def told(*a):
        said.extend(a)

    monkeypatch.setattr(ses, "write_text", write)
    monkeypatch.setattr(ses.research_paper, "place", lambda app, work: placed.append((app, work)) or "Saved.")
    s = SimpleNamespace(hands_free=told, doing=told, stopping=False)
    b = SimpleNamespace(provider=None)
    result = asyncio.run(ses.Session.write_document(s, b, document_request("write an essay about cats")))
    app, work = placed[0]
    assert (result.status, result.summary, app) == ("done", "Saved.", "")
    assert work.title == "Essay about cats" and work.words == 7 and b.kept_text == work.text
    assert [x.said for x in work.doc().blocks] == ["Cats sleep a lot.", "They also purr."] and "<h1>Essay about cats</h1>" in work.html()
    assert "Writing the essay" in said


@pytest.mark.parametrize("said", ["write an essay about cats", "type up a resignation letter"])
def test_from_the_request_to_the_document(monkeypatch, said):
    """Nothing is pressed and nothing is typed: "type up a ..." was typed out as those words."""
    placed = []

    async def write(provider, what, words):
        return "The text."

    monkeypatch.setattr(ses, "write_text", write)
    monkeypatch.setattr(ses.research_paper, "place", lambda app, work: placed.append(work.asked) or "Saved.")
    monkeypatch.setattr(FakeProvider, "brief", True, raising=False)
    lines, events, calls = talk(monkeypatch, said)
    assert placed == [said.split(" ", 2)[-1] if said.startswith("type up") else "an essay about cats"]
    assert not lines and not calls and "Saved." in events


def test_without_word_an_essay_goes_into_google_docs_too(monkeypatch, tmp_path):
    """The order of the owner holds for every text: Word, then Google Docs, then Notes."""
    pages, said = [], []

    async def write(provider, what, words):
        return "Cats sleep a lot."

    async def told(*a):
        said.extend(a)

    class Docs:
        async def fill(self, page, stopping):
            pages.append(page)
            return ""

    monkeypatch.setattr(ses, "write_text", write)
    monkeypatch.setattr(ses.destination, "installed", dict)
    monkeypatch.setattr(ses.destination, "google_docs", lambda b: Docs())
    monkeypatch.setattr(ses.research_paper.Path, "home", lambda: tmp_path)
    (tmp_path / "Documents").mkdir()
    s = SimpleNamespace(hands_free=told, doing=told, stopping=False)
    result = asyncio.run(ses.Session.write_document(s, SimpleNamespace(provider=None), document_request("write an essay about cats")))
    assert result.status == "done" and "Google Docs" in result.summary and "sources" not in result.summary
    assert "Cats sleep a lot." in pages[0] and (tmp_path / "Documents" / "Essay about cats.docx").exists()
    assert "Putting the essay into Google Docs" in said
