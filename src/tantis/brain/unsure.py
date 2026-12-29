"""Whether a question is one to look up, when its words do not say so.

20 December: asked why Nolan's "The Odyssey" (2026) shows the Trojan horse on a
beach, the 4B wrote five reasons of its own, twice over. The owner: when it is
not sure, it looks the answer up on Google, in Google's own box or on a page.
Some questions say so by their words (`answers.wants_lookup`); for the rest the
model is asked once, before it answers, whether it is sure.
"""

from __future__ import annotations

import re

from .answers import asks_to_act, is_chat, is_question, wants_lookup
from .look import _ask
from .prompt import page_is_here, working_on_screen

# 28 December: asked "certain that every fact is right", the 4B said "sure" for 21 of 30 niche facts and then made them up
# (a camera's lens mount, a film's director). Asked what to do, with examples, it says "unsure" for 29 of those 30.
UNSURE_PROMPT = """Someone asks a small assistant: "{task}"
It is small and often gets details wrong. Should it answer from memory, or look it up first?
Reply sure if this is common knowledge that hardly anyone gets wrong: school science and history, how common things work, what a word means, a famous work and its author, an everyday skill like cooking or fixing something at home.
Reply unsure if it is about one particular product, company, app, place, film, show, game or a person who is not a historic one; if it asks for an exact specification, size, price or count of such a thing; if it may have changed lately; or if the assistant would have to guess.
Examples: "why is the sky blue" sure. "how do I boil an egg" sure. "how does an engine work" sure. "who wrote Hamlet" sure. "what lens mount does the Zebulon X2 use" unsure. "who directed the film Harbor Nine" unsure. "how many people live in Millbrook" unsure.
Reply with one word: sure or unsure."""
UNSURE_TIMEOUT_S = 4.0  # longer, and the answer from memory goes on as before
LOOK_IT_UP = " Look it up online."
# Words, maths and code are written, not looked up; a question about what is on the screen is read there.
_WRITTEN = re.compile(
    r"\b(?:solve|calculate|compute|simplify|integrate|derivative|equation|code|program|script|function|essay|poem|story|joke|translate|rewrite|spell|grammar"
    r"|recipe|ideas?|advice|should i|what do you think|your (?:opinion|favou?rite))\b|\d\s*[-+*/^=×÷]\s*\d"
    r"|\d\s*(?:times|plus|minus|divided by|over|to the power of|squared|cubed|percent of|% of)\b",
    re.I,
)
_ABOUT_HERE = re.compile(r"\b(?:screen|this|these|that one|here|my|mine|me|i|we|our)\b", re.I)


def may_be_unsure(task: str) -> bool:
    """A question of fact that the model would answer from memory."""
    said = " ".join(task.split())
    return (
        0 < len(said) <= 300
        and is_question(said)
        and not (
            is_chat(said) or asks_to_act(said) or wants_lookup(said) or page_is_here(said) or working_on_screen(said)
        )
        and not _WRITTEN.search(said)
        and not _ABOUT_HERE.search(said)
    )


async def unsure(provider, task: str) -> bool:
    """True when the model says it is not sure; False when it is, or says nothing in time."""
    said = await _ask(provider, UNSURE_PROMPT.format(task=" ".join(task.split())[:300]), None, 4, UNSURE_TIMEOUT_S)
    return bool(re.match(r"\W*unsure\b", said, re.I))


def to_look_up(task: str) -> str:
    """The request as the brain gets it: looked up, as if the user had said so."""
    return task.rstrip() + LOOK_IT_UP
