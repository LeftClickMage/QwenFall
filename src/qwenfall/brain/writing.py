""" "Type me an essay about the Great Depression, 300 words", with a note open.

With the screen and the rules for commands in front of it, the 4B refused, or
wrote two thirds of the length (17 December), in half of the tries. Asked for
only the text it wrote 9 of 9, from 7% under to 27% over the length. So it
writes, and the code types.
"""

from __future__ import annotations

import re

from ..commands import MAX_TYPE_CHARS, quote
from .look import _ask

MOST_WORDS = 1200
_LENGTHS = {
    "essay": 250,
    "paragraph": 90,
    "story": 200,
    "short story": 250,
    "poem": 80,
    "speech": 200,
    "letter": 150,
    "article": 250,
}
_ONES = "one two three four five six seven eight nine ten eleven twelve".split()
_NUMBER = rf"(?:\d{{1,2}},?\d{{3}}|\d{{2,3}}|(?:an?|{'|'.join(_ONES)}|fifteen) (?:hundred|thousand)(?: (?:and )?fifty)?|fifty)"
_KIND = rf"(?:{'|'.join(sorted(_LENGTHS, key=len, reverse=True))})"
_POLITELY = r"(?:(?:can|could|would|will) you |please |now |just |okay,? |ok,? |i want (?:you )?to |uh,? |um,? )*"
_HERE = r"(?: (?:in(?:to|side)?|on) (?:here|(?:this|the|my) (?:new |open )?(?:note|document|doc|page|file)|the notes? app|notes)| here)"
_ASKS = re.compile(
    rf"{_POLITELY}(?P<verb>type|write)(?: (?:out|up))?(?: me)?(?: out)?(?P<here0>{_HERE})? (?:an? |the )?"
    rf"(?:(?P<n1>{_NUMBER})[\s-]+words? (?:long )?)?(?P<kind>{_KIND})(?P<rest>\b.*)",
    re.I | re.S,
)
_LONG = re.compile(
    rf"[\s,.]*(?:and |that (?:is|has) |with |of |make (?:it|sure it(?:'s| is)) |it should be |in )*(?:about |around |exactly |at least )?(?P<n>{_NUMBER}) words?(?: long| in length)?",
    re.I,
)
# Something on the screen, or more to do: the model's.
_NOT_ALONE = re.compile(
    r"\b(?:screen|this|these|that (?:he|she|they)|it|page|above|below|website|article|and then|then|after that|send|save|search|look up|open|click|copy|paste|new note|email|message)\b", re.I
)  # fmt: skip
_TEXT_APPS = re.compile(
    r"(?:notes|textedit|pages|microsoft word|word|bear|obsidian|notion|stickies|craft|ulysses|ia writer)", re.I
)
PROMPT = (
    "Write {what}, {n} words long. Reply with only the text itself: no title, no headings, no lists, no word count."
)


def number(said: str) -> int:
    low = said.lower().replace(",", "").replace("-", " ")
    if low.isdigit():
        return int(low)
    first, *rest = low.split()
    if low == "fifty":
        return 50
    n = 15 if first == "fifteen" else 1 if first in ("a", "an") else _ONES.index(first) + 1
    return n * (1000 if rest[0] == "thousand" else 100) + (50 if "fifty" in rest else 0)


def writing_request(task: str, app: str | None) -> tuple[str, int] | None:
    """(what to write, how many words), when that is all `task` asks for and
    the app in front takes text. "Write me an essay" without a place is answered in QwenFall."""
    if not app or not _TEXT_APPS.fullmatch(app) or len(task) > 300:
        return None
    said = " ".join(task.replace("\u2019", "'").split()).strip(" .!?")
    m = _ASKS.fullmatch(said)
    if m is None:
        return None
    rest, n = m["rest"], m["n1"]
    if hit := _LONG.search(rest):
        n, rest = n or hit["n"], rest[: hit.start()] + rest[hit.end() :]
    rest, places = re.subn(_HERE, "", rest, flags=re.I)
    rest = re.sub(r"\s+(?:please|for me)$", "", rest.strip(" ,.!?"), flags=re.I).strip(" ,.")
    if m["verb"].lower() == "write" and not (places or m["here0"]):
        return None
    if not re.match(r"(?:about|on|of|for|to|where|explaining|describing|saying) \S", rest, re.I) or _NOT_ALONE.search(
        rest
    ):
        return None
    kind = m["kind"].lower()
    words = number(n) if n else _LENGTHS[kind]
    if not 20 <= words <= MOST_WORDS:
        return None
    return f"{'an' if kind[0] in 'aeiou' else 'a'} {kind} {rest}", words


async def write_text(provider, what: str, words: int) -> str:
    """The text, of about that length; "" when the model wrote nothing usable."""
    text = ""
    for _ in range(2):
        said = await _ask(
            provider, PROMPT.format(what=what, n=words), None, round(words * 2.2) + 150, 30 + words / 8, lines=True
        )
        if len(said.split()) > len(text.split()):
            text = said
        if len(text.split()) >= 0.8 * words:
            break
    text = re.sub(r"(?m)^#+ .*\n+|\*\*|^\s*\(?\d+ words\)?\s*$", "", text).strip()
    return text if len(text.split()) >= min(20, words // 2) else ""


def type_lines(text: str) -> list[str]:
    """`type` lines of a length that one command takes, cut between sentences."""
    out, rest = [], re.sub(r"\n{2,}", "\n\n", text)
    while len(rest) > MAX_TYPE_CHARS - 200:
        part = rest[: MAX_TYPE_CHARS - 200]
        cut = max(part.rfind(". "), part.rfind("\n")) + 1 or part.rfind(" ") + 1 or len(part)
        out.append(rest[:cut])
        rest = rest[cut:]
    return ["type " + quote(part) for part in [*out, rest] if part]
