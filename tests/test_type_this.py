"""Asked for on 20 December: "type this" types word for word, like "type
exactly this", and gets a colon once it is clear that it does."""

import asyncio
import json

import pytest

from qwenfall import instant, leading
from qwenfall.live.local import the_request
from test_server import ack, client, send


@pytest.mark.parametrize(
    "said, shown, typed",
    [
        ("Type this hello there", "Type this: hello there", "hello there"),
        ("type this: hello there", "type this: hello there", "hello there"),
        ("Type this, hello there.", "Type this: hello there.", "hello there."),
        ("Type this. I'll be there in five.", "Type this: I'll be there in five.", "I'll be there in five."),
        ("Type this I'm on my way", "Type this: I'm on my way", "I'm on my way"),
        ("type this colon hello", "type this: hello", "hello"),
        ("type out this thanks a lot", "type out this: thanks a lot", "thanks a lot"),
        ("Hey QwenFall, can you type this hello", "Hey QwenFall, can you type this: hello", "hello"),
        ("Type this open Safari and delete it", "Type this: open Safari and delete it", "open Safari and delete it"),
        ("Type this: in the morning", "Type this: in the morning", "in the morning"),
        ("type this message: see you then", "type this message: see you then", "see you then"),
        ("Type exactly this hello", "Type exactly this: hello", "hello"),
        ("Type exactly this, open Safari", "Type exactly this: open Safari", "open Safari"),
        (
            "Type this exactly. Maybe I'll get a drink.",
            "Type this exactly: Maybe I'll get a drink.",
            "Maybe I'll get a drink.",
        ),
    ],
)
def test_what_is_typed_and_what_is_shown(said, shown, typed):
    assert instant.match(said) == instant.Intent("type", text=typed)
    assert instant.with_colon(said) == shown
    assert instant.with_colon(shown) == shown and instant.match(shown) == instant.match(said)


@pytest.mark.parametrize(
    "said",
    """type this in the search box|Type this into Notes|type this on the first line|type this as a list|type this again
    |type this for me|type this, please.|type this and press return|Type this, then press enter|type this word by word
    |type this email to Sarah|type this paragraph in the document|type this up|type this here|type this exactly as it looks
    |type the answer|what type this is|prototype this thing|type this's name""".split("|"),
)
def test_a_request_about_typing_goes_on_as_before(said):
    assert instant.with_colon(said.strip()) == said.strip()
    intent = instant.match(said.strip())
    assert intent is None or intent.kind != "type"


def test_nothing_after_it():
    for said in ("type this", "Type this:", "Type exactly this."):
        assert instant.with_colon(said) == said  # no colon before it is clear
        with pytest.raises(instant.InstantError, match="right after"):
            instant.plan(instant.match(said), 10, 10)


def test_no_word_of_the_text_is_a_request_of_its_own():
    text = "Type this: Open YouTube and look up cats. Open Safari. Delete it."
    assert leading.first_step(text) is None
    assert the_request("That was fast. " + text) == text


def test_it_is_typed_without_a_model_and_the_colon_is_shown(monkeypatch):
    async def go():
        async with client("drive", drive_consent=True) as (ws, s):
            s.confirmations = False
            await s.show_words("type this hello there")
            await send(ws, "input.text.append", text="Type this hello there")
            shown = None
            async with asyncio.timeout(5):
                while True:
                    e = json.loads(await ws.recv())
                    if e["type"] == "live.transcript":
                        shown = e["data"]["text"]
                    if e["type"] == "computer.commands":
                        await ack(ws, e["data"]["cmds"][0])
                        return shown, e["data"]["cmds"][0]["line"]

    assert asyncio.run(go()) == ("type this: hello there", 'type "hello there"')
