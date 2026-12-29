""" "Type me an essay ...": the model writes only the text, the code types it (19 December 2026)."""

import asyncio

import pytest

from tantis.brain.writing import type_lines, write_text, writing_request
from tantis.commands import MAX_TYPE_CHARS, parse_line


@pytest.mark.parametrize(
    "said, what, words",
    [
        ("Type me an essay about the Great Depression, make it 300 words.", "an essay about the Great Depression", 300),
        ("Type me an essay uh that is one hundred words about the Great Depression.", None, 0),
        ("Type me a 100-word essay about the Great Depression.", "an essay about the Great Depression", 100),
        ("Can you type a two hundred word story about a dog?", "a story about a dog", 200),
        ("Write me a paragraph about cats in this note", "a paragraph about cats", 90),
        ("type an essay on climate change that is five hundred words long please", "an essay on climate change", 500),
        ("Write me an essay about cats", None, 0),  # shown in Tantis's own box
        ("Type me an essay about this page", None, 0),
        ("Type me an essay about cats and then send it to Sarah", None, 0),
        ("Type hello", None, 0),
    ],
)
def test_what_is_asked(said, what, words):
    assert writing_request(said, "Notes") == ((what, words) if what else None)
    assert writing_request(said, "Orion") is None


def test_a_short_text_is_asked_for_again_and_long_ones_are_cut():
    class Model:
        said = ["word " * 120, "# Title\n\n" + "A sentence here. " * 100]

        async def stream(self, *a, **kw):
            yield self.said.pop(0)

    text = asyncio.run(write_text(Model(), "an essay about x", 300))
    assert len(text.split()) == 300 and not text.startswith("#")
    long = "This is one sentence of it. " * 300
    lines = type_lines(long)
    parsed = [parse_line(line) for line in lines]
    assert len(lines) > 3 and all(len(c.args["text"]) <= MAX_TYPE_CHARS for c in parsed)
    assert "".join(c.args["text"] for c in parsed) == long and parsed[0].args["text"].rstrip().endswith(".")


@pytest.mark.parametrize(
    "said, what, words",
    [
        ("write a short paragraph about why the moon causes tides and type it here", "a short paragraph about why the moon causes tides", 54),
        ("make a list of three things to bring to the beach and put it in this document", "a list of three things to bring to the beach", 24),
        ("write two sentences about seals here", "two sentences about seals", 40),
        ("give me five name ideas for a cat and type them where my cursor is", "five name ideas for a cat", 40),
        ("write two sentences about seals", None, 0),
        ("summarize this page and type it here", None, 0),
        ("write a reply to this message and put it here", None, 0),
        ("write my name here", None, 0),
        ("type it here", None, 0),
    ],
)
def test_and_type_it_here(said, what, words):
    """29 December, live: the model clicked into the middle of a sentence, typed there, clicked on the title and typed once more."""
    assert writing_request(said, "TextEdit") == ((what, words) if what else None)


def test_a_list_is_plain_text():
    class Model:
        async def stream(self, messages, images=(), max_tokens=0):
            assert "each item of a list on a line of its own" in messages[0].content
            yield "* **Sunscreen**\n* A towel\n* A hat"

    assert asyncio.run(write_text(Model(), "a list of three things to bring to the beach", 24)) == "Sunscreen\nA towel\nA hat"
