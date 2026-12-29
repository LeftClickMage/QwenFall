""" "Type me an essay about the Great Depression, 300 words", with a note open.

With the screen and the rules for commands in front of it, the 4B refused, or
wrote two thirds of the length (17 December), in half of the tries. Asked for
only the text it wrote 9 of 9, from 7% under to 27% over the length. So it
writes, and the code types.

27 December: what is typed up with no text field to type it into goes into a document (`document_request`).
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

from .. import documents
from ..commands import MAX_TYPE_CHARS, quote
from ..report_asks import _FIRST, _PLACE, _SECOND, _UM, _named
from ..wordings import casual, plain_ask, trimmed, without_ums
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
    rf"(?:(?P<n1>{_NUMBER})[\s-]+words? (?:long )?)?(?P<mods>(?:(?:very|short|brief|quick|little|small|long|detailed|nice|good|simple|formal|funny|silly|sad|happy|new) )*)(?P<kind>{_KIND})(?P<rest>\b.*)",
    re.I | re.S,
)
# "... and type it here", "... and put it in this document": the same as "write it here" at the start (29 December, live: the
# model clicked into the middle of a sentence, typed there, clicked on the title of the window and typed once more).
_THEN_HERE = re.compile(
    rf"[\s,]+(?:and |then |and then |so )?(?:please |just )*(?:type|write|put|insert|add|paste|enter|drop|stick|place) (?:it|that|them|this|those)(?: (?:in|down|out|right))?(?:{_HERE}| (?:at|where) (?:the|my) cursor(?: is)?)$", re.I
)
_MAKES = re.compile(
    rf"{_POLITELY}(?:type|write|make|create|draft|compose|generate|give|come up with|think of|list|do)(?: (?:out|up|down))?(?: me)? (?P<what>.+)", re.I | re.S
)
_COUNTED = re.compile(rf"\b(?P<n>\d{{1,2}}|{'|'.join(_ONES)}|an?|some|a (?:few|couple(?: of)?)) (?:[\w-]+ ){{0,2}}?(?P<of>sentences?|lines?|bullet points?|bullets|things|ideas|items|reasons|examples|names|tips|questions|facts|steps|words)\b", re.I)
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
    the app in front takes text. "Write me an essay" without a place is answered in Tantis."""
    if not app or not _TEXT_APPS.fullmatch(app) or len(task) > 300:
        return None
    said = " ".join(task.replace("\u2019", "'").split()).strip(" .!?")
    said, there = _THEN_HERE.subn("", said)
    m = _ASKS.fullmatch(said)
    if m is None:
        return _anything(said, bool(there))
    rest, n = m["rest"], m["n1"]
    if hit := _LONG.search(rest):
        n, rest = n or hit["n"], rest[: hit.start()] + rest[hit.end() :]
    rest, places = re.subn(_HERE, "", rest, flags=re.I)
    rest = re.sub(r"\s+(?:please|for me)$", "", rest.strip(" ,.!?"), flags=re.I).strip(" ,.")
    if m["verb"].lower() == "write" and not (places or m["here0"] or there):
        return None
    if not re.match(r"(?:about|on|of|for|to|where|explaining|describing|saying) \S", rest, re.I) or _NOT_ALONE.search(
        rest
    ):
        return None
    kind = m["kind"].lower()
    mods = m["mods"].lower()
    words = number(n) if n else round(_LENGTHS[kind] * (0.6 if re.search(r"short|brief|quick|little|small", mods) and kind != "short story" else 1.6 if re.search(r"long|detailed", mods) else 1))
    if not 20 <= words <= MOST_WORDS:
        return None
    kind = f"{mods}{kind}"
    return f"{'an' if kind[0] in 'aeiou' else 'a'} {kind} {rest}", words


def _anything(said: str, there: bool) -> tuple[str, int] | None:
    """ "Make a list of three things to bring to the beach and put it in this document": what is no essay, poem or the like."""
    bare, places = re.subn(rf"{_HERE}$", "", said, flags=re.I)
    if not (there or places) or (m := _MAKES.fullmatch(bare)) is None:
        return None
    what = re.sub(r"\s+(?:please|for me)$", "", m["what"], flags=re.I).strip(" ,.")
    if len(what.split()) < 3 or _NOT_ALONE.search(what) or _POINTS_AT.search(what) or re.match(r"(?:that|it|this|my|the (?!best|top|first|names|words))\b", what, re.I):
        return None
    m = _COUNTED.search(what)
    n = 3 if m is None or not m["n"].isdigit() and m["n"].lower() not in _ONES else int(m["n"]) if m["n"].isdigit() else _ONES.index(m["n"].lower()) + 1
    each = 0 if m is None else 20 if re.match(r"sentence|line|fact|reason|tip|step|question", m["of"], re.I) else 1 if m["of"].lower() == "words" else 8
    return what, min(MOST_WORDS, max(20, n * each or 60))


FREE = "Write {what}. Reply with only what was asked for, as plain text that goes straight into a document: no introduction, no comment, no Markdown. Write each item of a list on a line of its own."


async def write_text(provider, what: str, words: int) -> str:
    """The text, of about that length; "" when the model wrote nothing usable."""
    text = ""
    if not re.search(rf"\b{_KIND}\b", what.lower()[:60]):
        said = await _ask(provider, FREE.format(what=what), None, words * 4 + 150, 30 + words / 8, lines=True)
        return re.sub(r"(?m)^#+ +|\*\*|^(\s*)[*\u2022] +", r"\1", said).strip()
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


# -------------------------------------------------------------- into a document
# "Write an essay about cats", "type up a letter to my landlord": verbs of writing and making. "Type" alone goes where
# the keyboard is, and "give me" or "tell me" is answered in Tantis.
_OTHER_KINDS = ("short story", "essay", "story", "speech", "poem", "letter", "article")
# No part of a name such as "love poem" or "resignation letter"
_NOT_PART = r"(?:to|for|of|about|on|in|with|and|or|the|a|an|my|your|his|her|their|our|this|that|these|those|it|e-?mail|research|journal|scholarly|scientific|academic|user|code|python|back|down)"
_PLAIN_PART = {"short", "long", "quick", "little", "brief", "nice", "good", "great", "new", "simple", "full", "whole", "detailed", "second", "different", "formal", "professional"}
_ORDER = re.compile(
    r"(?:(?:hey|hi|ok(?:ay)?|so|please|now|just|actually|can|could|would|will|you|i|i'd|need|want|like|love|to|go|ahead|and|let's|help me)[\s,]+)*"
    r"(?P<verb>write(?: (?:up|out))?|type (?:(?:me|us) )?(?:up|out)|draft|compose|make|create|generate|prepare|produce|put (?:(?:me|us) )?together|whip (?:(?:me|us) )?up)"
    r"(?: (?:me|us))?(?: (?:up|out|together))? (?:a|an|another|one|some) "
    rf"(?:(?P<n1>{_NUMBER}|\d|{'|'.join(_ONES)})[\s-]+(?P<unit>words?|pages?|paragraphs?)(?: long)?[\s,]+)?"
    rf"(?P<mods>(?:(?!{_NOT_PART}\b)[\w'-]+[\s,]+){{0,3}}?)(?P<kind>{'|'.join(_OTHER_KINDS)})(?![\w'-])(?P<rest>.*)",
    re.I,
)
_LEADS_ON = re.compile(r"(?:about|on|of|for|to|where|explaining|describing|saying|arguing|comparing|asking|telling|thanking|inviting|requesting|congratulating|apologi[sz]ing|called|titled|that|why|from) (?!text\b)\S", re.I)
_SIZED = re.compile(rf"[\s,]*(?:and |that is |make it |it should be |in )*(?:about |around |at least )?(?P<n>\d|{_NUMBER}|{'|'.join(_ONES)})[\s-]+(?P<unit>pages?|paragraphs?)(?: long)?", re.I)
# Typed into what is open, or about it: as before.
_RIGHT_THERE = re.compile(
    r"\bhere\b|\b(?:in|into|on) (?:(?:this|that|the|my) (?:[\w-]+ )?(?:note|document|doc|box|field|page|file|form|chat|e-?mail|window|tab)s?|(?:apple )?notes|mail|gmail|outlook|messages|slack|discord|whats ?app)\b"
    r"|\bon (?:instagram|snapchat|facebook|twitter|reddit|medium|wikipedia|linkedin|tiktok|youtube)\b|\b(?:a )?new note\b",
    re.I,
)
_POINTS_AT = re.compile(
    r"\b(?:this|these|screen|above|below|attached|selected|highlighted|clipboard)\b|\b(?:about|on|of) (?:it|that|them)\b|\bthat (?:he|she|they) (?:sent|wrote|posted|shared)\b"
    r"|\bthe (?:video|article|page|e-?mail|message|document|doc|photo|picture|chat|assignment|prompt|question|post|thread|rubric)\b(?!\s+of\b)|\bquestion \d|\bwhat(?:'s| is) (?:on|open)\b"
    r"|\bwith (?:photos?|pictures?|images|prices)\b"  # more than a text
    r"|\bwhat (?:you|we) (?:just )?(?:said|told|found|wrote|did|talked)|\bmy (?:notes?|e-?mails?|messages?|files?|documents?|screen|assignment|resume)\b",
    re.I,
)
# Where the lines say something: a poem and a letter keep theirs.
_UNITS = {"page": 250, "paragraph": 90}


@dataclass
class Written:
    """A text that goes into a document: what `research_paper.place` asks of a paper."""

    what: str  # "essay"
    asked: str  # "an essay about cats"
    length: int  # words
    into: str = ""  # "Word", as named; "" for none
    typed: bool = False  # "type up": with a text field in front, it goes there
    text: str = ""
    references = ()
    form = documents.REPORT

    @property
    def title(self) -> str:
        said = self.asked.split(" ", 1)[1]
        return said[:1].upper() + said[1:]

    @property
    def words(self) -> int:
        return len(self.text.split())

    def lines(self) -> list[str]:
        return [line.strip() for line in self.text.split("\n") if line.strip()]

    def doc(self) -> documents.Doc:
        return documents.Doc(self.title, "", [documents.Text(line) for line in self.lines()])

    def html(self) -> str:
        return f"<h1>{html.escape(self.title)}</h1>" + "".join(f"<div>{html.escape(line)}</div><div><br></div>" for line in self.lines())


def document_request(task: str) -> Written | None:
    """An essay, a letter, a story, a speech, a poem or an article that is to be written into a document."""
    if len(task) > 300:
        return None
    said = " ".join(task.replace("\u2019", "'").split())
    said = trimmed(plain_ask(casual(" ".join(_UM.sub("", without_ums(said)).split())))).strip(" .!?")
    said = re.sub(r"\b(me|us)\s+like\s+(?=an?\s)", r"\1 ", said, flags=re.I)
    into = ""
    if m := _FIRST.match(said):
        into, said = _named(m), said[m.end() :]
    if places := list(_PLACE.finditer(said)):
        into = next((n for p in reversed(places) if (n := _named(p))), into)
    if into == "Notes" or _RIGHT_THERE.search(said):
        return None
    said = _PLACE.sub("", said)
    if not (m := _ORDER.match(said)):
        return None
    rest, n, unit = m["rest"], m["n1"], (m["unit"] or "word").lower().rstrip("s")
    if hit := _LONG.search(rest):
        n, unit, rest = hit["n"], "word", rest[: hit.start()] + rest[hit.end() :]
    elif hit := _SIZED.search(rest):
        n, unit, rest = hit["n"], hit["unit"].lower().rstrip("s"), rest[: hit.start()] + rest[hit.end() :]
    rest = re.sub(r"(?:[\s,]+(?:please|for me|thanks|thank you))+$", "", rest.strip(" ,.!?"), flags=re.I).strip(" ,.")
    mods = [w for w in re.findall(r"[\w'-]+", m["mods"].lower()) if w not in _PLAIN_PART]
    if not (_LEADS_ON.match(rest) or mods and not rest) or _SECOND.search(rest) or _POINTS_AT.search(rest):
        return None
    kind = m["kind"].lower()
    count = (number(n) if n.lower() not in _ONES else _ONES.index(n.lower()) + 1) if n else 0
    length = count * _UNITS.get(unit, 1) if n else _LENGTHS[kind]
    if not 20 <= length <= MOST_WORDS:
        return None
    name = " ".join([*m["mods"].replace(",", " ").split(), kind, rest]).strip()
    return Written(kind.split()[-1], f"{'an' if name[0].lower() in 'aeiou' else 'a'} {name}", length, into, m["verb"].lower().startswith("type"))
