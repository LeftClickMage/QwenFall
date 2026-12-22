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

UNSURE_PROMPT = """Someone asks: "{task}"
Can you answer that from memory and be certain that every fact in your answer is right today? Reply sure only for well-known facts that never change: history, science, geography, how things work, what words mean. Reply unsure for anything that can change over time (who holds a job, who won, the newest or best of something, how many, prices, rankings), anything from 2024 or later, the details of one film, show, book, game, product, person, place or company, or if you would have to guess. Reply with one word: sure or unsure."""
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
