""" "Type me an essay ...": the model writes only the text, the code types it (19 December 2026)."""

import asyncio

import pytest

from qwenfall.brain.writing import type_lines, write_text, writing_request
from qwenfall.commands import MAX_TYPE_CHARS, parse_line


@pytest.mark.parametrize(
    "said, what, words",
    [
        ("Type me an essay about the Great Depression, make it 300 words.", "an essay about the Great Depression", 300),
        ("Type me an essay uh that is one hundred words about the Great Depression.", None, 0),
        ("Type me a 100-word essay about the Great Depression.", "an essay about the Great Depression", 100),
        ("Can you type a two hundred word story about a dog?", "a story about a dog", 200),
        ("Write me a paragraph about cats in this note", "a paragraph about cats", 90),
        ("type an essay on climate change that is five hundred words long please", "an essay on climate change", 500),
        ("Write me an essay about cats", None, 0),  # shown in QwenFall's own box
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
