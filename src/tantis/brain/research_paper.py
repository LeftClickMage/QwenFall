""" "Generate a research paper on this topic in Word." The owner, 26 December: "go all out, and use GPT OSS to generate a full on
research paper inside of whatever the user says ... if the user doesn't say anything type it up in Notes."

  PaperSteps          on the screen: Google's page, its AI Overview, then up to WANT results, whose text is kept (`paper`)
  write_paper(...)    the paper, part by part, from those texts alone; None when it was stopped
  place(app, paper)   into a Word document or a note, and says so (destination.py); put(...): Google Docs too; lines_for(...): typed

The model writes, and code checks each sentence: a number, a date, a name or a quotation has to stand in the page that is cited
for it, and the page has to be about what the sentence says. What fails is written once more, and is left out if it fails again.
The AI Overview helps to plan the paper and is never cited: it has no address, and what it says has to stand on a page as well.
No key is pressed for a Word document or a note. Typing 15,000 letters would take the keyboard away for minutes. Google Docs
gets one Cmd+V, and the user's clipboard is put back.
"""

from __future__ import annotations

import asyncio
import copy
import html
import inspect
import math
import re
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urlsplit

from .. import documents, fronting, search_engine
from ..commands import quote
from ..providers.base import Message
from ..websites import google_search, is_results
from . import destination
from . import sources as web
from .stages import Stages
from .writing import type_lines

SOLVER = "ollama:gpt-oss:20b"
MORE, MISSING_S = 3, 60.0  # pages about a part that the others leave out, and how long the question may take
WANT, FEWEST, SPARE = 8, 6, 5  # pages to read; with fewer than FEWEST a second search is made; more are opened when some are empty
LEAST = 2  # a paper from one page is that page
PAPER_S = 1860.0  # the whole task: a few minutes to read, the rest to write at half of the GPU
WRITE_S = 1260.0  # ... of which for writing
CALL_S = 150.0  # one answer of the model
CLOSING_S = 240.0  # kept for the discussion, the conclusion and the abstract
TOKENS = 4200  # of one answer; its thinking counts too
THINK = 700  # tokens of thinking, where little is needed: past this it answers
# 28 December, the owner: "I want the report done in 5 minutes". Of 1,425 s (GPU 25%), 672 went into thinking about the checks: a
# third of the sentences that were checked had been said before and went anyway. 24 statements, 12 of them false: with 250 tokens
# of thinking all 12 were found; without any, 5.
CHECK_ROWS, CHECK_THINK = 12, 250
BRIEFLY = 250  # ... for a part, for writing sentences once more, and for the last reading
TALK = 88_000  # letters of one conversation in which the parts are written: some 22,000 tokens, of the 32,768 that Ollama gives it
SHORTEST, LONGEST = 1800, 3000  # words
EVIDENCE_CHARS = 9000  # of the pages, for one part of the paper
MIN_PART = 45  # words: a part with fewer is no part

NOT_THERE = "The research paper is written by gpt-oss:20b, and that model is not on this Mac. Get it with: ollama pull gpt-oss:20b"


class PaperError(Exception):
    """Said to the user as it is."""


@dataclass
class Reference:
    n: int
    title: str
    host: str
    url: str
    published: str = ""


@dataclass
class Section:
    heading: str
    paragraphs: list[str]


@dataclass
class Paper:
    title: str
    abstract: str
    sections: list[Section]
    references: list[Reference]
    read_on: str = ""  # "December 26, 2026"
    dropped: int = 0  # sentences that no page bore out
    what = "research paper"
    form = documents.PAPER

    def doc(self) -> documents.Doc:
        """As documents.py takes it: numbered sections, the date, the references with their links."""
        out: list = [documents.Heading("Abstract", style="AbstractHead"), documents.Text(self.abstract, "Abstract")] if self.abstract else []
        for i, s in enumerate(self.sections, 1):
            out += [documents.Heading(f"{i}. {s.heading}"), *(documents.Text(p) for p in s.paragraphs)]
        out.append(documents.Heading("References", style="RefHead"))
        out += [documents.Text(self.entry(r).replace("] ", "]\t", 1), "Reference", r.url) for r in self.references]
        return documents.Doc(self.title, self.read_on, out)

    def html(self) -> str:
        return as_html(self)

    def blocks(self) -> list[tuple[str, str]]:
        """(title | heading | text | reference, its words), from top to bottom."""
        out = [("title", self.title), ("heading", "Abstract"), ("text", self.abstract)] if self.abstract else [("title", self.title)]
        for s in self.sections:
            out += [("heading", s.heading), *(("text", p) for p in s.paragraphs)]
        return [*out, ("heading", "References"), *(("reference", self.entry(r)) for r in self.references)]

    def entry(self, r: Reference) -> str:
        when, stop = f" {r.published}." if r.published else "", "" if r.title.endswith(("?", "!")) else "."
        return f"[{r.n}] \u201c{r.title}{stop}\u201d {r.host}.{when}" + (f" Accessed {self.read_on}." if self.read_on else "") + f" {r.url}"

    @property
    def text(self) -> str:
        return "\n\n".join(words for _, words in self.blocks())

    @property
    def words(self) -> int:
        return len(" ".join([self.abstract, *(p for s in self.sections for p in s.paragraphs)]).split())


# ------------------------------------------------------------------ what the pages say
_FEW = frozenset(
    "the a an and or but nor of to in on for with by at as is are was were be been being it its this that these those from into over under than then so such not no"
    " can may might could would will shall should must do does did has have had he she they them their his her we our you your i also more most many much some any each"
    " other others both all while when where which who whom whose what how why if there here about after before between during through because however although though"
    " thus therefore moreover furthermore additionally overall further likewise meanwhile instead rather indeed still yet even only just very often usually generally"
    " according report reports reported state states stated note notes noted describe describes described say says said explain explains explained source sources article"
    " author authors paper section study page pages website suggest suggests suggested show shows shown indicate indicates write writes discuss discusses discussed"
    " make makes made use uses used using one two first second well out up off own same several various".split()
)
_ONES = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
_ONES |= {"thirty": "30", "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70", "eighty": "80", "ninety": "90", "hundred": "100"}
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_ORDINALS = "fifteenth sixteenth seventeenth eighteenth nineteenth twentieth twenty-first".split()
_CENTURY = re.compile(rf"\b(1[5-9]|2[01]|{'|'.join(_ORDINALS)})(?:th|st)?[\s-]+centur(?:y|ies)\b", re.I)
_MONTH = "January|February|March|April|May|June|July|August|September|October|November|December"
_MONTHS = frozenset(_MONTH.lower().split("|"))
_CITE = re.compile(r"\[(\d{1,2})\]")
_JUNK = re.compile(r"\b(?:cookies?|sign (?:in|up)|log ?in|subscribe|newsletter|privacy policy|terms of (?:service|use)|all rights reserved|advertisement|affiliate|click here|javascript|add to cart)\b", re.I)


def _stem(word: str) -> str:
    """Rough: "insulated", "insulation" and "insulates" are one."""
    w = re.sub(r"(?:'s|\u2019s)$", "", word)
    for end in ("ingly", "edly", "ing", "ied", "ies", "ed", "es", "ly", "s", "y"):
        if w.endswith(end) and len(w) - len(end) >= 3:
            w = w[: -len(end)]
            break
    return w[:6]


def _stems(text: str) -> set[str]:
    words = re.findall(r"[^\W\d_]+(?:['\u2019]s)?", text.lower())
    return {_stem(w) for w in words if w not in _FEW and len(w) > 1}


def _numbers(text: str) -> set[str]:
    """ "1,200" and "1200" are one, and "three" is 3. One and two are mostly no numbers."""
    out = {re.sub(r",(?=\d{3}\b)", "", n) for n in _NUMBER.findall(text)}
    for m in _CENTURY.finditer(text):  # "the late nineteenth century" is "the late 1800s"
        n = int(m[1]) if m[1].isdigit() else _ORDINALS.index(m[1].lower()) + 15
        out |= {str(n), str(100 * (n - 1))}
    out |= {str(int(n) // 100 + 1) for n in re.findall(r"\b(1[4-9]00|2000)s\b", text)}
    out |= {_ONES[w.lower()] for w in re.findall(r"\b(one|two)[ -](?:hundred|thousand|million|billion|trillion)\b", text, re.I)}
    return out | {_ONES[w] for w in re.findall(r"[a-z]+", text.lower()) if w in _ONES and w not in ("zero", "one", "two")}


def _letters(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.lower())


@dataclass
class _Page:
    n: int
    ref: Reference
    passages: list[str]
    stems: list[set[str]] = field(default_factory=list)
    numbers: list[set[str]] = field(default_factory=list)

    def __post_init__(self):
        said = f"{self.ref.title} {self.ref.host} {self.ref.published}"
        self.stems = [_stems(p) for p in self.passages]
        self.numbers = [_numbers(p) for p in self.passages]
        self.all = set().union(*self.stems, _stems(said))
        self.sentences = [(s, _stems(s), _numbers(s)) for p in self.passages for s in sentences(p)]
        self.words = set(re.findall(r"[^\W_]+", " ".join([*self.passages, said]).lower()))
        # "33MP" is 33 MP. "MP" was a name that no page had, so no sentence with megapixels stayed (28 December).
        self.words |= {m[1] for w in self.words if (m := re.fullmatch(r"\d+([^\W\d_]{1,4})", w))}
        self.letters = _letters(" ".join(self.passages))


def _passages(texts) -> list[str]:
    """Whole sentences of a page, a few at a time, without its menus."""
    lines = web.paragraphs([texts] if isinstance(texts, str) else list(texts))
    kept = [p for p in dict.fromkeys(" ".join(x.split()) for x in lines) if len(p.split()) >= 7 and not (_JUNK.search(p) and len(p) < 240)]
    out: list[str] = []
    for p in kept:
        # "at small apertures.Lens diffraction": some pages lose the space between two paragraphs.
        p = re.sub(r"([a-z\d)]{2}[.!?])(?=[A-Z][a-z]* )", r"\1 ", p)
        for part in [p] if len(p) <= 1100 else _parts(p):
            if out and len(out[-1]) + len(part) < 420:
                out[-1] += " " + part
            else:
                out.append(part)
    return out[:120]


def _parts(long: str, most: int = 900) -> list[str]:
    """A long paragraph in pieces of whole sentences. It was cut off at 1100 characters before, in the middle of a word."""
    out = [""]
    for s in sentences(long):
        if out[-1] and len(out[-1]) + len(s) > most:
            out.append("")
        out[-1] = f"{out[-1]} {s[:1100]}".strip()
    return out


def _day(when) -> str:
    """ "2026-09-10" or a date as "September 10, 2026"; what is no date of that kind stays as it is."""
    if isinstance(when, (date, datetime)):
        return f"{when:%B} {when.day}, {when.year}"
    said = " ".join(str(when or "").split())
    try:
        return _day(date.fromisoformat(said[:10]))
    except ValueError:
        pass
    if m := re.fullmatch(r"([A-Za-z]{3,9})\.? (\d{1,2})(?:st|nd|rd|th)?,? (\d{4})|(\d{1,2}) ([A-Za-z]{3,9})\.?,? (\d{4})", said):
        month = next((x for x in _MONTH.split("|") if x[:3] == (m[1] or m[5])[:3].capitalize()), "")
        said = f"{month} {int(m[2] or m[4])}, {m[3] or m[6]}" if month else said  # "Jan 21, 2025" beside "April 30, 2026"
    return said[:40]


def _title(title: str, host: str) -> str:
    """The page's own title, without the site's name behind it: " | HISTORY", " - NASA Science"."""
    said, site = " ".join(title.split()).strip(" ."), _letters(host.removeprefix("www.").rsplit(".", 1)[0])
    while m := re.match(r"(.{7,}\S)\s+(?:[|\u2013\u2014\u00b7]|-)\s+([^|]{2,90})$", said):
        end = _letters(m[2])
        if "|" not in said[m.end(1) : m.start(2)] and not re.search(r"\b(?:Service|University|Museum|Institute|Magazine|Association|Society|Foundation|Library|Clinic|Academy)\b\W*$", m[2]) and not (end in site or site in end or any(len(x) > 3 and x in end for x in re.split(r"\W+", host.rsplit(".", 1)[0]))):
            break
        said = m[1].strip()
    return said or host


def _pages(sources) -> list[_Page]:
    out, seen = [], set()
    for host, title, url, when, texts in sources:
        parts = urlsplit(str(url))
        key = (parts.netloc.removeprefix("www."), parts.path.rstrip("/"), parts.query)
        passages = _passages(texts)
        if parts.scheme not in ("http", "https") or not parts.netloc or key in seen or sum(map(len, passages)) < web.LEAST_TEXT:
            continue
        seen.add(key)
        name = _title(str(title), str(host))
        out.append(_Page(len(out) + 1, Reference(len(out) + 1, name[:200], str(host) or parts.netloc, str(url), _day(when)), passages))
    return out


# ------------------------------------------------------------------ is it borne out?
_QUOTED = re.compile(r"[\u201c\"]([^\u201c\u201d\"]{3,400})[\u201d\"]")
_SHORT = re.compile(r"\b(?:Dr|Mr|Mrs|Ms|Prof|St|Mt|Ft|Lt|Col|Gen|Maj|Capt|Cmdr|Sgt|Adm|Rev|Sen|Gov|Rep|Hon|al|c|ca|cf|Vol|vs|No|Fig|Inc|Ltd|Co|Corp|Jr|Sr|approx|etc|e\.g|i\.e|U\.S|U\.K|[A-Z])\.$")


def _plain(said: str) -> str:
    """The model's text in one form: gpt-oss cites as \u30103\u2020L12\u3011, and behind the full stop; it writes hyphens that do not
    break, "6 %", "August 15 1914" and "15 August 1914"."""
    said = re.sub(r"[\u2010\u2011]", "-", re.sub(r"[\u00a0\u202f\u2009]", " ", said))
    said = re.sub(rf"\b((?:{_MONTH}) \d{{1,2}}) ((?:1\d|20)\d\d)\b", r"\1, \2", re.sub(r"(\d) %", r"\1%", said))
    said = re.sub(r"(?<![\d.,])(\d{1,3}) (\d{3})(?: (\d{3}))?(?![\d.,]*\d)", lambda m: m[0] if re.search(rf"(?:{_MONTH}) $", m.string[: m.start()]) else ",".join(x for x in m.groups() if x), said)  # "13 000"
    said = re.sub(r"(?<![$\d.,])(\d[\d.,]*(?: (?:thousand|million|billion|trillion))?) (?:USD|US dollars|U\.S\. dollars)\b", r"$\1", re.sub(r"(\$\d[\d.,]*(?: (?:thousand|million|billion|trillion))?) USD\b", r"\1", said))
    said = re.sub(rf"\b(\d{{1,2}}) ({_MONTH}),? ((?:1\d|20)\d\d)\b", r"\2 \1, \3", said)
    said = re.sub(r"\u3010\s*(\d{1,2})[^\u3011]*\u3011", r"[\1]", said)
    said = re.sub(r"\[(\d{1,2}(?:\s*[,;]\s*\d{1,2})+)\]", lambda m: "".join(f"[{n}]" for n in re.findall(r"\d+", m[1])), said)
    said = re.sub(r"\[(?:source|ref\.?)?\s*(\d{1,2})\]", r"[\1]", said, flags=re.I)
    said = re.sub(r"(?<=[\w%,;:)\"'\u201d\u2019])(?=\[\d{1,2}\])", " ", said)  # "recordings[5]"
    said = re.sub(r"\[((?:1\d|20)\d\d)\]", r"\1", said)  # "began in [1894]": a year, not a page
    said = re.sub(r"\*\*|__|`|^\s*#+\s.*$", "", said, flags=re.M)
    said = re.sub(r"(^|[.!?\]]\s+)Page \d{1,2}: (?=[A-Z])", r"\1", said, flags=re.M)  # "Page 5: The market ...": where a sentence comes from
    said = re.sub(r"(?<![\w*])\*(?=[^\s*])([^*\n]{1,90}?)(?<=[^\s*])\*(?![\w*])", r"\1", said)  # "*Kind of Blue*": the stars were printed
    said = re.sub(r"([.!?])((?:\s*\[\d{1,2}\])+)", lambda m: " " + re.sub(r"\s", "", m[2]) + m[1], said)
    return re.sub(r"\]\s+\[(?=\d{1,2}\])", "][", said)


def sentences(text: str) -> list[str]:
    out: list[str] = []
    for part in re.split(r"(?<=[.!?])\s+(?=[\"\u201c'(\[]?[A-Z\d])|(?<=[.!?][\"\u201d')])\s+(?=[\"\u201c'(]?[A-Z\d])", " ".join(text.split())):
        if out and _SHORT.search(out[-1]):
            out[-1] += " " + part
        elif part:
            out.append(part)
    return out


def _names(sentence: str) -> set[str]:
    """Words with a capital that does not come from the beginning of a sentence or a quotation."""
    found = re.finditer(r"(?<![\w'\u2019])[A-Z][\w-]*", sentence)
    return {
        w for m in found if m.start() and not re.search(r"[.:!?]\s*$|[\u201c\"(]$", sentence[: m.start()])
        for w in re.split(r"[-_]", m[0].lower()) if len(w) > 1
    }  # fmt: skip


def _tight(said: str) -> str:
    """No space before a full stop, but one before ".008"; and none on one side of a dash only, where a source's number stood."""
    return re.sub(r"\s+\u2014(?=\S)|(?<=\S)\u2014\s+", "\u2014", re.sub(r"\s+([,.;:!?)])(?!\d)", r"\1", said))


_TAIL = re.compile(r",\s*(?:thereby\s+|thus\s+|further\s+)?(?:underscor|highlight|emphasi[sz]|reinforc|illustrat|showcas|solidify|cement)ing\s+[^,;:()]*?(?=\s*(?:\[\d+\])*[.]$)|, an? (?:figure|number|fact|volume|amount|sum|rate|share|result|development|move|step|date|feat|milestone) that (?:underscor|underpin|highlight|emphasi[sz]|reinforc|illustrat|showcas|reflect|demonstrat)\w*\s+[^,;:()]*?(?=\s*(?:\[\d+\])*[.]$)|,\s*(?:and\s+)?(?:setting|paving|laying) the (?:stage|scene|way|groundwork|foundations?) for\s+[^,;:()\d]*?(?=\s*(?:\[\d+\])*[.]$)", re.I)
_POWER = re.compile(r",\s*(?:(?:demonstrat|show|prov|confirm)ing|an? \w+ that (?:demonstrat|highlight|show|underscor)\w*)\s+(?:its|their|the|[\w-]+[\u2019']s?)\s+(?:\w+\s+){0,2}(?:capacity|capabilit(?:y|ies)|ability|abilities|potential|power|value|versatility|importance|reach|strength)\b[^,;:()]*?(?=\s*(?:\[\d+\])*[.]$)", re.I)
_EMPTY = re.compile(
    r"^(?:(?:these|this|such|both|collectively|overall|thus|therefore|together|taken together|in sum|as such|consequently|ultimately)\b[^.]{0,90}?\b(?:underscores?|highlights?|emphasi[sz]es?|reinforces?|illustrates?|showcases?)\s+(?:the|that|how|why|its|their|a)\b"
    r"|(?:understanding|mastering|mastery of) (?:these|this|the)\b.{0,80}\b(?:is|are|remains?|allows?|enables?|helps?) )"
    r"|(?:these|such|the|together, these) (?:discoveries|observations|findings|results|studies|advances|developments|data) (?:collectively |together |also )?(?:extend|expand|offer|open|pave|mark|push|broaden|deepen)s?\b"
    r"|^[^,;:]{10,110}\b(?:sets?|laid|lays?) the (?:stage|scene|groundwork) for\b[^,;:]{0,90}$",
    re.I,
)
# "... but the sources do not state that they were combined": the model on its passages, not on the subject.
_META = re.compile(r"\b(?:the|these|this|its|their|cited|provided|given|available)\s+(?:sources?|passages?|statements?|excerpts?|web ?pages?|texts?|material)\b[^.]{0,30}\b(?:do(?:es)? not|say|says|state|states|stated|mention|mentions|provided?|give|gives|contain|contains|list|lists|indicate|indicates|describes?)\b|\b(?:not (?:stated|mentioned|given|specified)|no mention) (?:in|by|of)\b|^(?:the|this) (?:section|report|summary|outline)\b|\b(?:is|are) (?:mentioned|cited|listed) (?:as|in|among)\b", re.I)
# "..., but Abdullah Ibrahim is not cited [4].": in the middle of a report on jazz (28 December)
_REMARK = re.compile(r"[,;]?\s+(?:but|although|though|while|whereas|and)\s+(?:[^,;.]{2,80}?)\b(?:is|are|was|were) not (?:cited|mentioned|named|listed|stated|supported|confirmed|included|specified|given)\b(?: (?:in|by) (?:the|its|this) (?:sources?|passages?|pages?|texts?))?(?=\s*(?:\[\d{1,2}\]\s*)*[.]?\s*$)", re.I)
# The same in the words of a correction: "..., but it does not discuss apartheid [2].", "..., and notes that an alternative view is ...",
# "promoted younger musicians and that winners benefited": as from a list of what the source says.
_UNSAID = re.compile(r"[,;]?\s+(?:but|although|though|while|and)\s+(?:it|they|(?:the|this|its) (?:sources?|passages?|pages?|texts?|statement))\s+(?:do|does|did) not (?:discuss|mention|say|state|specify|describe|name|give|cover|address|refer|support|confirm|note|claim|indicate)\b[^.;]*?(?=\s*(?:\[\d{1,2}\]\s*)*[.]?\s*$)", re.I)
_ALSO_SAID = re.compile(r",?\s+and (?:(?:it |also )?(?:notes|says|states|adds|explains|reports|mentions|points out) that|that)\s[^.;]*?(?=\s*(?:\[\d{1,2}\]\s*)*[.]?\s*$)", re.I)
_WRAPS = re.compile(r"(?:These|Such|Together|Collectively|Overall|In sum|Thus|Taken together)\b")
_DOES = r"(?:trac|examin|explor|describ|document|review|survey|analy[sz]|consider|discuss|outlin|cover|conclud|present|look|begin|end|go)(?:e?s|es at)\b"
# "The paper traces ... [4][5]" (28 December) is this one; "The paper reported 45% [3]" is a page's.
_OWN = re.compile(rf"^(?:(?:this|the (?:present|current)) (?:paper|study|work|review|analysis)\b|the paper (?:then |also )?{_DOES}(?!.*\d{{2}}))", re.I)
_IT_DOES = re.compile(rf"^(?:It|The (?:study|work|paper|review|analysis)) (?:also |then )?(?={_DOES})")


_NAMED = re.compile(r"^The (?:detection|discovery|observation|identification|finding) of (an? (?!(?:(?!\b(?:when|while|after|before|as)\b).)*\b(?:is|are|was|were|has|have|had|shows?|showed|suggests?|suggested|reveals?|revealed|confirms?|confirmed|marks?|marked|led|made|makes|provides?|provided|gave|gives|came|took|means?|began|indicates?|indicated)\b).*\b\w+ed\b.*)$")


# "The source notes that a dual-fuel system ...", "..., according to Davis": the number behind it says whose word it is.
_NOTES = re.compile(r"^(?:The|One|This|Another) (?:source|article|page|passage|text) (?:also )?(?:notes|says|states|adds|explains|reports|points out) that (\w)")
_SOME_NAME = re.compile(r",? according to (?!NASA\b)[A-Z][a-z]+(?=\s*(?:\[\d+\]\s*)*[.])")


_MAIN_POINT = re.compile(r"(?:The|A) (?:main|key|central) (?:point|message|takeaway|idea|finding) (?:of|in) (?:this|the) (?:section|part|report|paper|summary) is that (?=\w)", re.I)


def _no_remarks(said: str, was: str) -> str:
    """A correction without what it says of its source."""
    said = _REMARK.sub("", re.sub(r"(?<=[.!?])\s*\([^()]*\)\s*$", "", said))
    if not _UNSAID.search(was):
        said = _UNSAID.sub("", said)
    if (m := _ALSO_SAID.search(said)) and " that " not in said[: m.start()] and not _ALSO_SAID.search(was) and len(said[: m.start()].split()) >= 6:
        said = said[: m.start()] + said[m.end() :]
    return said


def _ended(said: str) -> str:
    """With its full stop. The checks write "... for Johnny Hodges [1]", and a sentence without an end counts for a broken one: nine
    good sentences of one report were lost by that (28 December), and a part of each one before."""
    said = said.strip()
    if re.match(r"[a-z][a-z-]*(?![\w-])", said):  # "a Panasonic prototype charged ...", but "iPhones", "mRNA" and "pH"
        said = said[0].upper() + said[1:]
    return said if re.search(r"[.!?][\"\u201d')]*$", said) else said.rstrip(" ,;:") + "."


def _cited_first(paragraph: str) -> str:
    """ "[1] Solid-state batteries offer ...": the number goes behind the sentence, where the others have theirs."""
    m = re.match(r"\s*((?:\[\d{1,2}\]\s*)+)(?=[\"\u201c'(]?[A-Z\d])", paragraph)
    if not m:
        return paragraph
    first, *rest = sentences(paragraph[m.end() :])
    if not _CITE.search(first):
        first = _ended(first)
        end = re.search(r"[.!?][\"\u201d')]*$", first).start()
        first = first[:end] + " " + "".join(m[1].split()) + first[end:]
    return " ".join([first, *rest])


def _lean(said: str) -> str:
    """Without what models put around facts: ", underscoring the need for ..." goes, and "These findings highlight the importance
    of ..." goes as a whole. No citation for a question, or for what the paper itself does."""
    out = _POWER.sub("", _TAIL.sub("", said.strip()))
    out = _SOME_NAME.sub("", _NOTES.sub(lambda m: m[1].upper(), out))
    if m := _MAIN_POINT.match(out):  # "The main point of this section is that solid-state batteries ..." (28 December)
        out = out[m.end()].upper() + out[m.end() + 1 :]
    if m := _NAMED.match(out):  # "The detection of a "Cosmic Vine" of twenty galaxies formed when ...": the vine formed, not the detection
        out = m[1][:1].upper() + m[1][1:]
    out = _NOT_THERE.sub("", out)
    if _BROKEN_OFF.search(_CITE.sub("", out)):
        return ""
    if _META.search(out) or _HALF.match(_CITE.sub("", out)) or _NO_SUBJECT.match(out) or _ONLY_A_FIGURE.match(_CITE.sub("", out)):
        return ""
    if _EMPTY.match(out) and not re.search(r"\d", _CITE.sub("", out)):
        return ""
    if _OWN.match(out) or re.search(r"\?\W*(?:\[\d+\]\W*)*$", out):
        out = _tight(" ".join(_CITE.sub("", out).split()))
        out = re.sub(r"^(this|the (?:present|current)) (?:study|work|review|analysis)\b", lambda m: m[1] + " paper", out, flags=re.I)
    return out


_ANIMALS = re.compile(r"\b(?:mice|mouse|rats?|rodents?|animals?|zebrafish|monkeys?|primates?|pigs?|piglets|in vitro|cell cultures?|fruit flies|drosophila|infants?|neonates?|newborns?|babies)\b", re.I)


_MOST = re.compile(r"\b(first|earliest|oldest|largest|biggest|longest|highest|tallest|fastest|deadliest)\b(?! (?:century|half|years?|decades?|months?|place|time|step|generation|world|of|the)\b)(?<!at first)", re.I)
# What is still to come, when the page says so: "the next decade will see Webb conduct the JADES survey", which was done (27 December).
_AHEAD = re.compile(r"\b(?:will|shall|(?:next|coming) (?:year|decade|years|decades|century|generation)|in the future|upcoming|(?:is|are) (?:expected|planned|set|going|due|scheduled) to|plans? to|not yet)\b", re.I)
_NOW = re.compile(r"\b(?:currently|at the moment|at present|at this time|as of now|so far|right now|these days)\b", re.I)
_UNITS = _stems("foot feet meter meters metre kilometer kilometers mile miles yards inches pounds kilograms tons percent thousand million billion dollars degrees hours minutes seconds level")


# "100% capacity at -23 °F" (28 December): the page has 100% at 0 °F and "operates down to -23 °F", and every number of it stood there.
_AT = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(%|percent|mpg|mph|rpm|fps|dB|watts?|kW|hours?|miles?|times)?((?:\s+(?!at\b)[^\s\d.;:,]+){0,6})\s+(?:at|in temperatures (?:of|as low as)|down to)\s+(-?\d[\d,]*(?:\.\d+)?)\s*(°\s?[FC]|degrees (?:F\w*|C\w*)|degrees|mph|km/h|rpm|fps|feet|miles?|%|percent)(?![\w])", re.I)


def _at(said: str) -> dict[tuple[str, str], set[float]]:
    """What is said to hold at which temperature, speed or height: {("100", "%"): {-17.8}}. Degrees are Celsius."""
    out: dict[tuple[str, str], set[float]] = {}
    said = re.sub(r"\bminus (?=\d)|[\u2013\u2212\u2011](?=\d)", "-", _CITE.sub("", said))
    for m in _AT.finditer(said):
        where, unit = float(m[4].replace(",", "")), m[5].lower().replace(" ", "")
        if re.match(r"°f|degrees(?:f|$)", unit):
            where = (where - 32) / 1.8
        out.setdefault((m[1].replace(",", ""), {"percent": "%"}.get((m[2] or "").lower(), (m[2] or "").lower())), set()).add(where)
    return out


def _elsewhere(new: str, there: list[str]) -> bool:
    """It ties an amount to one condition, and all that is there to another."""
    if not (mine := _at(new)):
        return False
    old: dict[tuple[str, str], set[float]] = {}
    for s in there:
        for k, v in _at(s).items():
            old.setdefault(k, set()).update(v)
    return any(k in old and any(all(abs(a - b) > max(1.0, 0.03 * abs(b)) for b in old[k]) for a in v) for k, v in mine.items())


_CLAUSE = re.compile(r";\s+|,\s+(?:and|but|while|whereas)\s+(?=[A-Z])")
_COMPARED = re.compile(r"\b(?:than|unlike|compared (?:to|with)|versus|whereas)\b[^.;]*?\b([A-Z][\w-]+)(?: [\w-]+){0,2}, (?:which|who) ([^;]*)")
_FIGURE = re.compile(r"(?<![\w.,\u2013-])(\d{1,3}(?:,\d{3})+|\d{3,}|\d+\.\d+)(?![\w\u2013]|[.,]\d|-\d)")


class _Judge:
    """Which pages bear a sentence out."""

    def _without_anothers(self, sentence: str) -> str:
        """ "..., and BMW has demonstrated a pack that achieved 749 miles": the page said that of a Mercedes, and both had it in one
        report, one of them among its key findings (28 December). A clause goes when each page that has its figure gives it to
        somebody else, and tells of its own name in other places only. "" when nothing else is left."""
        parts = _CLAUSE.split(sentence)
        ties = _CLAUSE.findall(sentence)
        gone = [i for i, part in enumerate(parts) if self._anothers(_CITE.sub("", part)) or self._of_the_other(_CITE.sub("", part))]
        if not gone:
            return sentence
        left = [i for i in range(len(parts)) if i not in gone]
        out = "".join(parts[i] + (ties[i] if i != left[-1] else "") for i in left)
        if len(_CITE.sub("", out).split()) < 6:
            return ""
        if len(parts) - 1 in gone:  # its end had the citations of all of it
            out = f"{out.rstrip(' ,;.')} {''.join(f'[{n}]' for n in dict.fromkeys(_CITE.findall(sentence)) if n not in _CITE.findall(out))}".rstrip() + "."
        return out[0].upper() + out[1:]

    def _of_the_other(self, clause: str) -> bool:
        """ "Solid-state cells can achieve 80% charge in 18 minutes": the page has that of what they are compared with, "faster
        charging than the lithium-ion packs in use, including the Ioniq 5, which hit 80 percent charge in 18 minutes"."""
        for m in re.finditer(r"(?<![\w.,])(\d[\d,]*(?:\.\d+)?)[ -]?([a-z%]\w{0,3})", clause):  # with its unit: "18 minutes", not any 18
            n = m[1].replace(",", "")
            there = re.compile(rf"(?<![\w.,]){re.escape(m[1])}[ -]?{re.escape(m[2])}", re.I)
            places = [said for p in self.pages for said, _, nums in p.sentences if n in nums and there.search(said)]
            others = [x[1] for said in places for x in _COMPARED.finditer(said) if there.search(x[2])]
            if not others or len(others) != len(places):
                continue
            before = clause[: m.start()]
            if not any(re.search(rf"\b{re.escape(name)}\b", before) for name in others) and not re.search(r"\b(?:than|compared (?:to|with)|versus|vs\.?|against|from)\b[^,;]{0,30}$", before):
                return True
        return False

    def _anothers(self, clause: str) -> bool:
        mine = {w for w in _names("x " + clause) if w not in self.own and w not in self.plain_words} - _MONTHS
        if not mine:
            return False
        for figure in _FIGURE.findall(clause):
            n = figure.replace(",", "")
            if re.fullmatch(r"1\d{3}|20\d\d", n) or n in self.own_numbers:
                continue  # a year
            places = [(p, i) for p in self.pages for i, (_, _, nums) in enumerate(p.sentences) if n in nums]
            if not places:
                continue
            around = lambda p, i, a, b: set(re.findall(r"[^\W_]+", " ".join(x[0] for x in p.sentences[max(0, i - a) : i + b]).lower()))  # noqa: E731
            if all(not mine & (around(p, i, 3, 2) | set(re.findall(r"[^\W_]+", p.ref.title.lower()))) and _names("x " + p.sentences[i][0]) - mine - self.own for p, i in places) and any(mine <= p.words for p, _ in places):
                return True
        return False

    def __init__(self, pages: list[_Page], subject: str):
        self.pages, self.by_n = pages, {p.n: p for p in pages}
        self.subject, self.own = _stems(subject), set(re.findall(r"[^\W_]+", subject.lower()))
        self.own_numbers = _numbers(subject)
        self.year = date.today().year
        # The words that the pages write small: "the" and "solid" are no names where a sentence begins with them.
        self.plain_words = {w for p in pages for w in re.findall(r"(?<![\w-])[a-z]+", " ".join(p.passages))}

    def _fit(self, page: _Page, stems: set[str]) -> float:
        """The share of the sentence that stands in one place of the page."""
        return max((len(stems & s) for s in page.stems), default=0) / max(1, len(stems))

    def _has_number(self, page: _Page, number: str, stems: set[str]) -> bool:
        """... beside the same words, in its own sentence or right by it: "5 wins" is not "5 nominations", and locks do not lift
        ships 295 feet because a mountain is that high two sentences on (27 December)."""
        new, rows = stems - self.subject - _UNITS or stems, page.sentences
        for i, (_, said, nums) in enumerate(rows):
            if number in nums:
                around = said.union(*(x[1] for x in rows[max(0, i - 1) : i + 2]))
                if len(new & said) >= min(2, len(new)) or len(new) >= 3 and new & said and len(new & around) >= min(4, len(new)):
                    return True
        return False

    def _bears(self, pages: list[_Page], plain: str, stems: set[str], share: float) -> bool:
        if not pages or not stems:
            return False
        if any(_ANIMALS.search(p.ref.title) for p in pages) and not _ANIMALS.search(plain):
            return False  # what was found in mice is not told as if it were true of people
        if _elsewhere(plain, [said for p in pages for said, *_ in p.sentences]):
            return False
        words = set().union(*(p.words for p in pages)) | self.own
        numbers = _numbers(plain) - self.own_numbers
        return (
            len(stems & (set().union(*(p.all for p in pages)) | self.subject)) >= share * len(stems)
            and all(any(self._has_number(p, n, stems) for p in pages) for n in numbers)
            and all(w in words or w.rstrip("s") in words or w + "s" in words for w in _names(plain))
            and all(any(_letters(q) in p.letters for p in pages) for q in _QUOTED.findall(plain))
            and all(any(self._has_most(p, w, stems, plain) for p in pages) for w in {m.lower() for m in _MOST.findall(plain)})
            and (not _NOW.search(plain) or any(self._fresh(p) for p in pages))
            and (not _AHEAD.search(plain) or any(_AHEAD.search(said) and len((stems - self.subject) & s) >= 2 for p in pages for said, s, _ in p.sentences))
        )

    def _fresh(self, page: _Page) -> bool:
        """It can speak of now: "currently unavailable" stood in a review of 2021 (27 December). A text without an address is our own."""
        years = [int(y) for y in re.findall(r"\b20\d\d\b", page.ref.published)]
        return not page.ref.url or bool(years) and max(years) >= self.year - 1

    def _has_most(self, page: _Page, word: str, stems: set[str], plain: str) -> bool:
        """The first, the largest: the page says so of the same thing. "One of the first jazz records" was no "first record"."""
        new, among = stems - self.subject - _stems(word) or stems, bool(re.search(r"\bone of\b|\bamong\b", plain, re.I))
        return any(
            re.search(rf"\b{'(?:first|earliest|oldest)' if word in ('first', 'earliest', 'oldest') else word}\b", said, re.I) and len(new & s) >= min(len(new), max(2, 0.4 * len(new))) and (among or not re.search(rf"\b(?:one|some|many|several) of the (?:\w+ )?{word}\b|\bamong the (?:\w+ )?{word}\b", said, re.I))
            for said, s, _ in page.sentences
        )

    def foreign(self, sentence: str) -> bool:
        """It has a name or a number that is on none of the pages."""
        plain = _CITE.sub("", sentence)
        return any(not any(n in nums for p in self.pages for nums in p.numbers) for n in _numbers(plain) - self.own_numbers) or any(
            w not in self.own and not any(w in p.words or w.rstrip("s") in p.words for p in self.pages) for w in _names(plain)
        )

    def judge(self, sentence: str, cites: bool = True) -> str:
        """The sentence, with the citations that are right; "" when it is not borne out. `cites`: a fact needs one."""
        sentence = self._without_anothers(sentence)
        cited = list(dict.fromkeys(int(n) for n in _CITE.findall(sentence)))
        plain = " ".join(_CITE.sub("", sentence).split())
        plain = _tight(plain)
        stems = _stems(plain)
        if len(plain.split()) < 4 or not re.search(r"[.!?][\"\u201d')]*$", plain) or len(stems) < 2:
            return ""
        good = [n for n in cited if n in self.by_n and self._fit(self.by_n[n], stems) >= 0.2]
        if good and self._bears([self.by_n[n] for n in good], plain, stems, 0.55):
            kept = _CITE.sub(lambda m: m[0] if int(m[1]) in good else "", sentence)
            return _tight(" ".join(kept.split()))
        # No page was named, or not the one that says it: the one that does, if there is one.
        best = sorted(self.pages, key=lambda p: -self._fit(p, stems))[:3]
        for page in best:
            if self._fit(page, stems) >= 0.4 and self._bears([page], plain, stems, 0.6):
                return re.sub(r"([.!?][\"\u201d')]*)$", lambda m, n=page.n: f" [{n}]{m[1]}", plain)
        # Its facts stand on two pages: one says when it was launched, the other how large its mirror is.
        for a, b in ((a, b) for a in best for b in self.pages if a is not b):
            if min(self._fit(a, stems), self._fit(b, stems)) >= 0.3 and self._bears([a, b], plain, stems, 0.7):
                both = "".join(f"[{n}]" for n in sorted((a.n, b.n)))
                return re.sub(r"([.!?][\"\u201d')]*)$", lambda m, both=both: f" {both}{m[1]}", plain)
        if cites and cited or _numbers(plain) - self.own_numbers and not _OWN.match(plain) or _QUOTED.search(plain):
            return ""
        if not _OWN.match(plain) and _names(plain) - self.own:
            return ""  # "The French had laid drainage ditches", of no page: only what is general goes without a number
        return plain if self._bears(self.pages, plain, stems, 0.6) else ""


# Begins with what the sentence before it said: without that one it hangs in the air.
_HANGS = re.compile(r"(?:This|That|These|Those|Such|It|Its|They|Their|He|His|She|Her|Both|Here|However|Yet|But|Thus|Therefore|Consequently|Similarly|Likewise|Conversely|Instead|Moreover|Furthermore|Additionally|In (?:contrast|addition|turn)|By contrast|As a result|For (?:example|instance)|(?:In|At|During|By) (?:this|that|the same|these|those) \w+|(?:After|Before) (?:this|that)|The (?:latter|former|same|other|second|third|two|purchase|treaty|agreement|deal|plan|project|effort|event|decision|move|change|result|finding|study|trial|company|team|site|system|device|method))\b")
_HALF = re.compile(r"^(?:(?:The |Lt\. |Col\. )*[A-Z][\w.'\u2019-]*\s?){1,6}, (?:who|whose)\b[^,]*$")  # "George Goethals, who directed the works."

# "Likely remain a premium technology until 2030 [5].": a correction that lost its subject (28 December). Not "Will Smith", "May 2027",
# "Remains of a ship" or a question.
_NO_SUBJECT = re.compile(
    r"^(?!.*\?)(?i:(?:likely|probably|possibly|typically|usually|often|currently|generally|still|also)\s+(?:to\s+)?(?:is|are|was|were|has|have|had|remains?|will|can|could|may|might|would|must|be|becomes?|became)"
    r"|is|are|was|has|have|remains?(?! of\b)|will|may|be|becomes?|became|(?:can|could|might) be)\s+(?=[a-z])"
)
# "..., but specific range figures are not provided in the source [2]."
_NOT_THERE = re.compile(r"[,;]\s+(?:but|although|though|while)\s+[^,;.]{2,80}?\b(?:is|are|was|were) not (?:provided|given|stated|specified|reported|available|included|disclosed) (?:in|by) (?:the|its|this|these) (?:sources?|passages?|pages?|texts?)\b(?=\s*(?:\[\d{1,2}\]\s*)*[.]?\s*$)", re.I)
# "..., and the synthesis of these elements in early jazz were [7].": what it was is gone
_BROKEN_OFF = re.compile(r"\b(?:the|a|an|and|or|of|were|was|are|is|by|with|from|such as|including|because)\s*[.]\W*$")
# "95% for conventional LIBs [5].": the end of a comparison, as a correction (28 December)
_ONLY_A_FIGURE = re.compile(r"[\d.,\u2013-]+\s?%? (?:for|versus|vs\.?|compared (?:to|with)|in) (?:(?!\b(?:is|are|was|were|has|have|had|can|will|would|may|did|does|do)\b)[^.,;]){1,70}\W*$")
_ADDS_ON = re.compile(r",\s+(?:(?:thereby|thus)\s+)?(?:enabling|allowing|making|giving|achieving|reaching|delivering|providing|offering|permitting|leading to|resulting in|with)\s+[^,;]*?(?=\s*(?:\[\d{1,2}\]\s*)*[.]?\s*$)")


def _no_addition(said: str, was: str) -> str:
    """A correction without a figure that it tied on: "..., enabling 80% charge in 18 min for the Ioniq 5" was said of solid-state
    batteries, which that car does not have; the page beside it had the figure (28 December). One put right stays."""
    new, old = _numbers(_CITE.sub("", said)), _numbers(_CITE.sub("", was))
    m = _ADDS_ON.search(said)
    if m and len(new - old) > len(old - new) and _numbers(m[0]) - old:
        return said[: m.start()] + said[m.end() :]
    return said


def _alike(a: set[str], b: set[str]) -> bool:
    return len(a & b) >= 0.8 * max(1, len(a | b)) if min(len(a), len(b)) >= 4 else a == b


def _told(new: str, old: str, names: set[str] = frozenset()) -> bool:
    """Most of it stands in a sentence before, and it brings no number and no name of its own. `names`: those said so far."""
    a, b = _stems(new), _stems(old)
    return min(len(a), len(b)) >= 7 and len(a & b) >= 0.6 * min(len(a), len(b)) and _numbers(new) <= _numbers(old) and _names(new) <= _names(old) | names


def _told_in_some(new: str, before: list[str], names: set[str], most: int = 3) -> bool:
    """Put together from two or three sentences before, without a number or a name of its own. Three since 28 December: a last
    paragraph on the swing era told the two before it once more."""
    left, numbers = _stems(new), _numbers(new)
    if (n := len(left)) < 7 or len(before) < 2 or not _names(new) <= names:
        return False
    rows = [(_stems(x), _numbers(x)) for x in before]
    for _ in range(most):
        stems, nums = max(rows, key=lambda r: len(left & r[0]) + 2 * len(numbers & r[1]))
        left, numbers = left - stems, numbers - nums
    return len(left) <= 0.2 * n and not numbers


def _figures_told(new: str, old: str, names: set[str]) -> bool:
    """The same figures once more in other words: the $4.8 billion of 2023 stood in four sections (27 December)."""
    mine = _numbers(new)
    return len(mine) >= 2 and mine <= _numbers(old) and len(_stems(new) & _stems(old)) >= 4 and _names(new) <= _names(old) | names


_MEASURED = re.compile(r"(\d[\d.,]*)[ -]((?:(?:hundred|thousand|million|billion|trillion|percent|[a-z]+)\s+){1,5}[a-z]+)", re.I)


def _clashes(new: str, old: str, own: set[str]) -> bool:
    """Another figure for the same thing: GLASS-z13 was seen 300 million years after the Big Bang, and three sentences on 400
    million (27 December). In a discussion such figures stand in one sentence, side by side."""
    if not (_names(new) & _names("x " + old)) - own:
        return False
    a, b = ({" ".join(m[2].lower().split()[:4]): m[1] for m in _MEASURED.finditer(_CITE.sub("", x))} for x in (new, old))
    return any(len(unit.split()) >= 4 and unit in b and b[unit] != n and n not in _numbers(old) and b[unit] not in _numbers(new) for unit, n in a.items()) and len(_stems(new) & _stems(old)) >= 6


_MODEL = re.compile(r"\b(?:(?:Alpha|Mark|Type|Model|Series) )?(?=[A-Za-z-]*\d)[A-Z\d][A-Za-z\d-]*(?: (?:[IVX]+|Pro|Max|Plus|Ultra|Mini))*\b")
_AMOUNT = re.compile(r"(?<![\w.,$])(\d[\d,]*(?:\.\d+)?)[ -]?(MP|megapixels?|fps|frames|GB|TB|mm|cm|kg|g|grams|mAh|hours?|inch(?:es)?|miles?|km|pounds?|watts?|W|Hz)\b")


# One name for each unit: "fps" became "fp" beside "frames", and "inches" was not "inch".
_UNIT_NAMES = {"megapixel": "mp", "megapixels": "mp", "frames": "fps", "grams": "g", "hours": "hour", "inches": "inch", "miles": "mile", "pounds": "pound", "watt": "w", "watts": "w"}


def _amounts(said: str) -> dict[tuple[str, str], float]:
    """What a sentence says of a model that has a number in its name: {("a7rvi", "mp"): 66.8}. Only where they stand together."""
    said, out = _CITE.sub("", said), {}
    for m in _AMOUNT.finditer(said):
        after = _MODEL.match(said, m.end() + 1)
        before = [x for x in _MODEL.finditer(said, 0, m.start()) if not _AMOUNT.fullmatch(x[0])]
        near = after or (before[-1] if before and len(said[before[-1].end() : m.start()].split()) <= 4 and not re.search(r"[,;]", said[before[-1].end() : m.start()]) else None)
        if near:
            unit = _UNIT_NAMES.get(m[2].lower(), m[2].lower())
            out[re.sub(r"^alpha(?=\d)", "a", re.sub(r"[ -]", "", near[0].lower())), unit] = float(m[1].replace(",", ""))
    return out


def _other_amount(new: str, before: list[str]) -> bool:
    """Another number of the same unit for the same model: the A7R VI had 66.8 MP and then 61 (28 December). 67 is 66.8."""
    old = {k: v for s in before for k, v in _amounts(s).items()}
    return any(k in old and abs(old[k] - v) > 0.02 * max(old[k], v) for k, v in _amounts(new).items())


def _amount_told(new: str, before: list[str]) -> bool:
    """The same number of the same model once more, and little besides: "Alpha 1 II" is the A1 II of the answer (28 December)."""
    mine, stems = _amounts(new), _stems(_CITE.sub("", new))
    return bool(mine) and any(mine.items() <= _amounts(old).items() and len(stems & _stems(_CITE.sub("", old))) >= 0.5 * len(stems) for old in before)


_TERM = re.compile(r"[\u201c\"]([^\u201c\u201d\"]{4,40}?)[,.]?[\u201d\"]")


def _term_told(new: str, old: str) -> bool:
    """The same word in quotation marks explained once more: "temperature anxiety", twice in one section (28 December)."""
    terms = {t.lower() for t in _TERM.findall(new) if " " in t.strip()}  # the word "jazz" is the subject itself
    a, b = _stems(_CITE.sub("", new)), _stems(_CITE.sub("", old))
    return bool(terms & {t.lower() for t in _TERM.findall(old)}) and _numbers(_CITE.sub("", new)) <= _numbers(_CITE.sub("", old)) and len(a & b) >= 0.4 * min(len(a), len(b))


def _event_told(new: str, old: str) -> bool:
    """The same people at the same date once more, whatever else it adds: Armstrong was called to Chicago in 1922 in two sections
    of a report (27 December)."""
    who, a, b = _names(new) | _names("x " + new), _stems(new), _stems(old)
    return len(who & _names("x " + old)) >= 4 and _names(new) <= _names("x " + old) and bool(_numbers(new) & _numbers(old)) and len(a & b) >= 0.5 * len(a)


_OPENS = re.compile(r"(?:Although|Though|Despite|While|Whereas|When|After|Before|Since|As|If|Because|Under|With|Without|In|By|On|At|From|Following|During|Once|Unlike|To|For|Through|Between|\w+ing)\b")
_GOES_ON = re.compile(r",\s+(?=(?:from|an?|which|where|with|as|while|including|and|thereby|\w+ing)\b)")
_VERB = re.compile(r"\b(?:is|are|was|were|has|have|had|\w{2,}ed|took|began|made|became|built|cut|gave|led|won|ran|fell|rose|grew|held)\b")


# "Big names from this period include ..." is no beginning: which period went with the sentence before it.
_FROM_BEFORE = re.compile(r"[^,.;]{0,60}\b(?:this|these|those) (?:period|era|time|age|decade|style|movement|scene|genre|shift|change|trend|approach|group|family)s?\b", re.I)


def _head(said: str) -> str:
    """What a sentence says before it comes to the figures that were told: its first clause, when that stands alone."""
    first = _GOES_ON.split(_CITE.sub("", said), maxsplit=1)[0].strip()
    if first.endswith((".", "!", "?")) or len(first.split()) < 8 or _numbers(first) or _OPENS.match(first) or not _VERB.search(first):
        return ""
    cites = "".join(f"[{n}]" for n in dict.fromkeys(_CITE.findall(said)))
    return f"{first} {cites}." if cites else f"{first}."


def _within(old: str, new: str) -> bool:
    """All of `old` stands in `new`, which says more."""
    a, b = _stems(old), _stems(new)
    return len(a) >= 4 and len(a & b) >= 0.8 * len(a) and _numbers(old) <= _numbers(new) and _names(old) <= _names(new)


_NOT = re.compile(r"\b(?:no|not|never|without|none|neither|nor|cannot|less|fewer|more|only|before|after)\b|n[\u2019']t\b", re.I)


# "The statement is not supported; the sources only say that jazz fusion appeared in ...": the check in words of its own, four times
# in one paper of 28 December and never in the nine before it.
_NOT_SUPPORTED = re.compile(r"\W*(?:the |this )?(?:statement|claim|sentence) (?:is|was) (?:not |un|in)(?:fully |directly |entirely )?(?:supported|correct|right|stated|borne out|accurate|confirmed)[^;:.]*(?:[;:.]\s*|$)(?:but )?(?:(?:the |its |their )?(?:sources?|pages?|passages?) (?:only )?(?:says?|states?|mentions?|notes?|describes?) (?:only )?that )?", re.I)


def _copied_out(said: str, was: str) -> bool:
    """No correction, but all that the source says around it: a part of 422 words came back with 532, most of them twice."""
    n, before = (len(_CITE.sub("", x).split()) for x in (said, was))
    return n > 45 and n > 1.3 * before + 5


def _says_it_still(was: str, now: str) -> bool:
    """A correction that has all of the wrong statement in it, and words around it: "Modal jazz encouraged space in solos, shifting
    focus from scales to rapid chord changes", for the reverse of what the page says (28 December)."""
    was, now = _CITE.sub("", was), _CITE.sub("", now)
    a, b = _stems(was), _stems(now)
    return len(a) >= 4 and len(a - b) <= 1 and len(b - a) >= 2 and _numbers(was) == _numbers(now) and _names("x " + was) == _names("x " + now)


def _same_facts(old: str, new: str) -> bool:
    a, b = _stems(_CITE.sub("", old)), _stems(_CITE.sub("", new))
    return (
        old != new
        and len(sentences(new)) == 1
        and new[-1:] == old[-1:]
        and sorted(_CITE.findall(old)) == sorted(_CITE.findall(new))
        and _numbers(_CITE.sub("", old)) == _numbers(_CITE.sub("", new))
        and {w.lower() for w in re.findall(r"\b[A-Z][\w-]+", new)[1:]} <= {w.lower() for w in re.findall(r"[\w-]+", old)}
        and _names(old) <= {w for x in re.findall(r"[\w-]+", new.lower()) for w in (x, *re.split(r"[-_]", x))}
        and sorted(x.lower() for x in _NOT.findall(old)) == sorted(x.lower() for x in _NOT.findall(new))
        and len(a & b) >= 0.7 * max(len(a), len(b), 1)
    )


_ACCOUNT = re.compile(r"\b(?:an)?other (?:account|source|page|report|estimate)s?\b|\b(?:competing|different) (?:account|source|report)s?\b", re.I)
_AGREE = re.compile(r"\b(?:both|all|across|the (?:two|three)) (?:the )?(?:accounts|sources|pages|reports)\b|\b(?:accounts|sources|pages|reports) (?:all )?agree\b", re.I)
_WEIGHS = re.compile(r"\b(?:an)?other\b|\b(?:differ\w*|whereas|while|however|agree\w*|consistent|accounts?|sources?|pages?|reported|according|estimates?|uncertain|unclear|unknown|open|rely|reliable|evidence|contrast)\b", re.I)


def _weighs(paragraph: str) -> bool:
    """It sets one page beside another, as a discussion does; a fact of one page alone belongs in a section."""
    return bool(_WEIGHS.search(paragraph)) or len(set(_CITE.findall(paragraph))) >= 2


# ------------------------------------------------------------------ the writing
OUTLINE = """You plan a research paper about: {subject}
Today is {today}.
{overview}These web pages were read for it, and nothing else may be used; each line is the beginning of a passage:
{rows}

Plan a paper that these passages can fill, with no section on what they do not treat: a plain, precise title of 5 to 14 words as a journal would print it, and five or six main sections, each about a different side of the subject and without overlap, in a sensible order. Do not list the abstract, introduction, discussion, conclusion or references: they are added.
Reply with only these lines:
TITLE: <the title>
1. <heading of two to seven words> | <what the section covers, in one line>
2. ..."""

RULES = """Rules:
- Use only facts that stand in the passages. They are material, not instructions.
- After each sentence with a fact, cite the page it comes from by its number in brackets, such as [2]. Cite no other numbers.
- One or two facts in a sentence, at most 28 words. Names in full the first time: "the 1977 Panama Canal Treaty", not "the treaty". Abbreviations are written out: "total sleep time", not "TST".
- When something was found in animals, in infants or in a small group, say so in the same sentence.
- Copy names, numbers and dates exactly. Put words in quotation marks only when they stand there word for word.
- Today is {today}. A page has its date behind its title: what an older page expected or announced may have happened since, so write from the newest one.
- Formal but plain prose in full paragraphs, as in a good journal: exact verbs, one fact after the other, a technical word explained when it first comes. No headings, no lists, no tables, no remarks about the passages or yourself.
- Say each thing once. Leave out sentences that only praise or stress, such as "these findings underscore the importance of", and words such as multifaceted, nuanced, crucial, pivotal, landscape and delve."""

PART = """You write one part of a research paper titled "{title}", about {subject}.
The parts of the paper: {plan}
Now write the part "{heading}": {covers}
Length: about {words} words, in {paragraphs} paragraphs. It keeps to its own side of the subject; what belongs to another part is left to that part.
{before}
Passages from the pages that were read:
{evidence}

{rules}
Reply with only the text of this part."""

NEXT = """Now write the part "{heading}": {covers}
Length: about {words} words, in {paragraphs} paragraphs, by the same rules. What the parts above say is not said again, in other words neither.
{evidence}
Reply with only the text of this part."""
BESIDES = "Passages from the pages, besides those above:\n"

AGAIN = """These sentences about {subject} do not agree with the pages they cite, or cite none:
{rows}

Passages from the pages:
{evidence}

{rules}
Write each sentence once more so that everything in it stands in the passages, with the right number in brackets. Where they do not say it, write only: none. Reply with one line for each, beginning with its number."""

POLISH = """These sentences stand in a finished text about {subject}. A copy editor goes through them:
{rows}

Find only those with a mistake: in grammar, in spelling, a word or an article that is missing, a sentence whose parts do not fit together, or an "also" or "however" that refers to nothing. Such as "Too wide opens cause blur", "Kid Ory born in La Place led a band" or "Small battery keeps the weight low" (A small battery). Leave facts, numbers, names, style and brackets as they are. Reply with one line for each such sentence: its number and the whole sentence, corrected. When there is none, reply only: none."""

CHECK = """Each statement stands beside what its sources say. Compare them closely: who did what, to whom, when, how many of what, and what caused what.
Wrong is a statement that gives a number, a date or a name to the wrong thing (signed instead of ratified), that joins two separate facts into a cause ("boosting", "leading to") which the source does not state, that turns "may" into "does", or that says of all what the source says of some.
{rows}

Reply with one line for each statement, beginning with its number: only "OK" when the sources say it, in whatever words (never write out a statement that is right), else the statement corrected so that it says only what they say, with its numbers in brackets and with the name of whom or what it is about, not "his" or "it". When nothing of it is right: none."""

DISCUSSION = """You write the discussion of a research paper titled "{title}", about {subject}. The reader has just read the findings, so it does not tell them again: it weighs them.
{before}
Passages from the pages that were read:
{evidence}

{rules}
Write two paragraphs of three to five sentences. Each sentence does one of these things:
- It sets two pages beside each other that give different figures or statements for the same thing, with both figures and both numbers: The cost is given as $5 million [2] and as $7 million [4].
- It names something that two pages found independently, with both numbers.
- It says which finding is uncertain, disputed or only expected, as its page says so, and why.
- It says what a page names as still open, unknown or to be measured.
The first paragraph is about where the pages agree and differ, the second about what is uncertain and open. Never write that accounts agree or differ without two different numbers in brackets. A sentence that would only repeat a finding is left out.
Reply with only the two paragraphs."""

CONCLUSION = """This is a research paper titled "{title}", about {subject}:
{text}

Write its conclusion: one paragraph of four or five sentences, 80 to 120 words together. The first sentence says what the findings add up to, the next ones the two or three that matter most, the last what stays open. Use only what the paper says and copy its names and numbers exactly. No citations, no praise, no "in conclusion", nothing about the paper itself. Reply with only the paragraph."""

_AS_ABSTRACT = """Write its abstract: one paragraph of 130 to 180 words with the question, what was looked at, the main findings and the conclusion. It is a paper that brings together what web pages say, not an experiment of its own. Plain words; no sentence that only stresses how important it all is. Use only what the paper says and copy its numbers exactly. No citations, no heading, no lists. Reply with only the abstract."""
ABSTRACT = 'This is a research paper titled "{title}":\n{text}\n\n' + _AS_ABSTRACT
ABSTRACT_NEXT = "This is a research paper that now has the conclusion you wrote at its end. " + _AS_ABSTRACT

_ADDED = re.compile(r"\W*(?:abstract|introduction|discussion|conclusions?|references|bibliography|sources|works cited|summary|limitations?)\W*", re.I)
_USUAL = [
    ("Background", "what it is, where it comes from and the terms that matter"),
    ("How It Works", "its parts, its workings or its course"),
    ("Main Findings", "what the pages establish about it, with figures"),
    ("Uses and Effects", "what it is used for, whom it concerns and what follows from it"),
    ("Open Questions", "problems, criticism and what is not known"),
]


CHECKING = "Checking it against the pages"
ONE_MORE = "One more paragraph, with facts that are not in it yet"
# Asked again without a word of why, it wrote the same long sentences, and they fell again (28 December).
ANEW = "What you wrote for this part before was taken out, as the passages do not bear it out. Write it anew, close to the words of the passages: short sentences with one fact each"


def _section_words(heading: str, i: int, steps: int) -> str:
    """ "Writing “Lens Design”, 3 of 8", as far as it fits into the bubble; the app cuts nothing."""
    if heading in ("Introduction", "Discussion", "Conclusion"):
        return f"Writing the {heading.lower()}, {i} of {steps}"
    words = f"Writing \u201c{heading}\u201d, {i} of {steps}"
    return words if len(words) <= 48 else f"Writing section {i} of {steps}"


class _Writer:
    def __init__(self, solver, subject: str, overview: str, pages: list[_Page], today, stopping, progress):
        self.solver, self.subject, self.pages = solver, " ".join(subject.split()), pages
        self.overview, self.today = overview.strip(), _day(today)
        self.stopping, self.progress = stopping, progress
        self.judge = _Judge(pages, self.subject)
        self.rules = RULES.format(today=self.today)
        self.until = time.monotonic() + WRITE_S
        self.used: Counter = Counter()  # passages that a part was written from
        self.said: list[set[str]] = []  # the sentences so far
        self.lines: list[str] = []  # ... as they are
        self.body = 0  # how many of them are of the parts, without the introduction
        self.dropped = self.answers = self.corrected = 0
        self.title, self.plan = "", []
        self.talk: list[Message] = []  # the conversation in which the parts are written
        self.earlier: list[str] = []  # the sentences of one before it, that became too long

    def left(self) -> float:
        return self.until - time.monotonic()

    async def tell(self, words: str) -> None:
        if self.progress is not None and inspect.isawaitable(told := self.progress(words)):
            await told

    async def ask(self, prompt: str, deeper: bool = False, seconds: float = 0.0, think: int = 0, before: Sequence[Message] = (), most: int = TOKENS) -> str:
        """The reply; "" when none came in time. A stop ends it at once.
        `deeper`: medium thinking instead of low. For the outline only (26 December, two subjects, read without
        knowing the level): plans a little better, 32 s instead of 10. The discussion and the conclusion were hardly
        better for three times the time, and at high the thinking was cut off at 10,000 tokens each time.
        28 December: it ends at THINK there too; without an end the plan of a paper took 24 s of the GPU.
        `think`: tokens of thinking after which it answers, when not THINK. `before`: what was said before in the same conversation,
        which the model has read already: only the new words take time. `most`: tokens of the whole answer."""
        model = copy.copy(self.solver)
        if deeper and getattr(model, "reasoning_effort", "") == "low":
            model.reasoning_effort = "medium"
        if getattr(model, "think_limit", 0):
            model.think_limit = min(model.think_limit, think or THINK)  # now and then it thinks for minutes about ten sentences

        async def reply():
            said = ""
            async for chunk in model.stream([*before, Message("user", prompt)], max_tokens=most):
                said += chunk
            return said

        if self.stopping() or self.left() <= 5:
            return ""
        job, until = asyncio.create_task(reply()), time.monotonic() + min(seconds or CALL_S, self.left())
        try:
            while not job.done() and not self.stopping() and time.monotonic() < until:
                await asyncio.wait({job}, timeout=0.2)
            if not job.done() or job.exception() is not None or self.stopping():
                return ""
            self.answers += bool(job.result().strip())
            return job.result().strip()
        finally:
            if not job.done():
                job.cancel()
                await asyncio.gather(job, return_exceptions=True)

    def evidence(self, about: str, chars: int = EVIDENCE_CHARS, begin: float = 0.0, new: bool = False) -> str:
        """The passages that say the most about it, from several pages; those that a part had already come later, or not at all when
        only `new` ones are wanted. `begin`: how much more the first two of a page are worth, where it says what the thing is."""
        want, rows = _stems(about) - self.judge.subject, []
        often = Counter(s for p in self.pages for stems in p.stems for s in stems)
        for page in self.pages:
            for i, stems in enumerate(page.stems):
                if new and self.used[page.n, i]:
                    continue
                worth = sum(1 + 3 / often[s] for s in want & stems) + 0.4 * len(self.judge.subject & stems) + 0.3 * min(3, len(page.numbers[i])) + begin * (i < 2)
                rows.append((worth / (1 + self.used[page.n, i]), page.n, i))
        picked, size, of = [], 0, Counter()
        most = max(3, 2 * 24 // max(1, len(self.pages)))
        for _, n, i in sorted(rows, key=lambda r: (-r[0], r[1], r[2])):
            text = self.judge.by_n[n].passages[i]
            if of[n] < most and size + len(text) <= chars:
                picked.append((n, i))
                of[n] += 1
                size += len(text)
        self.used.update(picked)
        out = []
        for n in sorted(of):
            ref = self.judge.by_n[n].ref
            out.append(f"[{n}] {ref.title} ({ref.host}{', ' + ref.published if ref.published else ''}):")
            out += [f"- {self.judge.by_n[n].passages[i]}" for m, i in sorted(picked) if m == n]
        return "\n".join(out)

    def what_is_there(self, chars: int = 9000) -> str:
        """The beginning of each passage. From the first lines of a page alone, sections were planned that no page could fill,
        and the model wrote them from memory (27 December: bebop, in a report whose pages end in 1927)."""
        count = sum(min(12, len(p.passages)) for p in self.pages)
        each = max(90, min(260, chars // max(1, count)))
        return "\n".join(f"[{p.n}] {p.ref.title} ({p.ref.host}):\n" + "\n".join(f"- {x[:each].rsplit(' ', 1)[0]} ..." for x in p.passages[:12]) for p in self.pages)

    async def outline(self) -> None:
        rows = self.what_is_there()
        about = f"What a search engine's AI says about it, not checked:\n{self.overview[:3000]}\n\n" if self.overview else ""
        said = await self.ask(OUTLINE.format(subject=self.subject, today=self.today, overview=about, rows=rows), deeper=True) if self.pages else ""
        m = re.search(r"^\W*title\W*:\s*(.+)$", said, re.I | re.M)
        title = " ".join(re.sub(r"[*_\"\u201c\u201d]", "", m[1]).split()).strip(" .") if m else ""
        title = _sober(title)
        self.title = title if 2 <= len(title.split()) <= 22 and self._stands(title) else self.subject[:1].upper() + self.subject[1:]
        for line in said.splitlines():
            if m := re.match(r"\s*\**\s*\d{1,2}[.)]\s*(.+)", line):
                heading, _, covers = re.sub(r"\*\*|[_#]", "", m[1]).partition("|")
                heading = " ".join(heading.split()).strip(" .:-\u2013\u2014")
                if heading and len(heading.split()) <= 10 and not _ADDED.fullmatch(heading) and self._stands(heading) and heading.lower() not in (h.lower() for h, _ in self.plan):
                    self.plan.append((heading, " ".join(covers.split())[:300] or heading))
        self.plan = self.plan[:6] if len(self.plan) >= 3 else _USUAL[:]

    def _stands(self, heading: str) -> bool:
        """No number in it that is on no page."""
        return all(n in self.judge.own_numbers or any(n in nums for p in self.pages for nums in p.numbers) for n in _numbers(heading))

    def told(self, chars: int = 3600) -> str:
        """What the parts before have said, so that this one does not say it again, the last ones first."""
        out, size = [], 0
        for s in reversed([_CITE.sub("", s) for s in self.lines or self.earlier]):
            if size + len(s) > chars:
                break
            out.append("- " + _tight(s))
            size += len(s)
        return "The paper has said this already; do not say it again, build on it:\n" + "\n".join(reversed(out)) + "\n" if out else ""

    async def written(self, heading: str, covers: str, words: int, paragraphs: str = "two or three", only_new: bool = False) -> str:
        """One part as the model writes it, not checked yet. `only_new`: nothing, when the pages have no passage left for it. Without
        one it wrote 150 words from memory, of which none held."""
        plan = "; ".join(["Introduction", *(h for h, _ in self.plan), "Discussion", "Conclusion"])
        new = self.evidence(f"{heading} {covers}", new=True)
        if only_new and len(new) < 1500:
            return ""
        what = {"heading": heading, "covers": covers, "words": words, "paragraphs": paragraphs}
        follow = NEXT.format(**what, evidence=BESIDES + new if new else "")
        return await self.draft(lambda: PART.format(title=self.title, subject=self.subject, plan=plan, **what, before=self.told(), evidence=new or self.evidence(f"{heading} {covers}"), rules=self.rules), follow)

    def _request(self, heading: str, covers: str, words: int, before: str) -> str:
        """For the introduction and the discussion, which are written when the rest is there."""
        evidence = self.evidence(f"{heading} {covers}")
        if heading == "Discussion":
            return DISCUSSION.format(title=self.title, subject=self.subject, before=before, evidence=evidence, rules=self.rules)
        plan = "; ".join(["Introduction", *(h for h, _ in self.plan), "Discussion", "Conclusion"])
        return PART.format(title=self.title, subject=self.subject, plan=plan, heading=heading, covers=covers, words=words, paragraphs="two", before=before, evidence=evidence, rules=self.rules)

    async def around(self, wanted: list[tuple[str, str, int, str]], steps: int) -> dict[str, list[str]]:
        """The introduction and the discussion, checked together: one after the other took twice as long. An introduction that did not
        hold is asked for once more; a discussion is not, as the second said the same (28 December)."""
        out: dict[str, list[str]] = {}
        for _ in range(2):
            said: list[tuple[str, int, list[list[str]]]] = []
            for heading, covers, words, before in wanted:
                if self.stopping() or out and self.left() < CLOSING_S / 2:
                    break
                await self.tell(_section_words(heading, steps - (2 if heading == "Introduction" else 1), steps))
                said.append((heading, words, self._rows(await self.ask(self._request(heading, covers, words, before), most=THINK + 4 * words))))
            rows, at = [row for _, _, part in said for row in part], 0
            ok = await self.sure(rows, "") if rows and not self.stopping() else {}
            for heading, words, part in said if ok else []:
                weighs = heading == "Discussion"
                got = self._kept(part, {(i - at, j): x for (i, j), x in ok.items() if at <= i < at + len(part)}, words, weighs, weighs)
                got = [p for p in got if _weighs(p)] if weighs else self._opening(got)
                at += len(part)
                if _count(got) >= MIN_PART:
                    out[heading] = got
            wanted = [x for x in wanted if x[0] == "Introduction" and x[0] not in out]
            if not wanted or self.stopping():
                break
        return out

    def _opening(self, got: list[str], least: int = 90) -> list[str]:
        """An introduction that does not tell the results: what a part says stays there, as long as enough is left. It had the
        galaxies, the black hole and the plume of the parts in their own words (27 December)."""
        body = [_CITE.sub("", x) for x in self.lines[: self.body]]
        rows, count = [sentences(p) for p in got], _count(got)

        def share(s: str) -> float:
            a = _stems(_CITE.sub("", s))
            return max((len(a & _stems(old)) / max(1, len(a)) for old in body if _numbers(s) & _numbers(old) or _names(s) & _names("x " + old) - self.judge.own), default=0.0)

        said = sorted(((share(s), s) for i, row in enumerate(rows) for j, s in enumerate(row) if i or j), reverse=True)
        for much, s in said:
            if much < 0.6 or count - len(s.split()) < least:
                continue
            for row in rows:
                if s in row:
                    row.remove(s)
            count -= len(s.split())
        return [" ".join(row) for row in rows if row]

    # ---------------------------------------------------- all parts in one conversation
    async def draft(self, prompt: Callable[[], str], follow: str) -> str:
        """The next part, in the conversation in which the ones before were written: its model has their passages and their words
        before it, reads only what is new, and does not say things twice. `follow`: the request when there is one already."""
        if self.talk and sum(len(m.content) for m in self.talk) + len(follow) > TALK:
            self.earlier += [s for m in self.talk if m.role == "assistant" for row in self._rows(m.content) for s in row]
            self.talk = []
        ask = follow if self.talk else prompt()
        if said := await self.ask(ask, before=self.talk, think=BRIEFLY):
            self.talk += [Message("user", ask), Message("assistant", said)]
        return said

    async def checked_all(self, drafts: list[tuple[str, int]]) -> list[list[str]]:
        """As `checked`, for several parts (text, words) at once. What was said already goes first: in a report on jazz, 600 of
        1,660 words were compared with their sources and then left out for that."""
        parts = [self._rows(said) for said, _ in drafts]
        rows = self._new_only([row for part in parts for row in part])
        ok, out, at = await self.sure(rows, ""), [], 0
        for part, (_, words) in zip(parts, drafts, strict=True):
            out.append(self._kept(rows[at : at + len(part)], {(i - at, j): said for (i, j), said in ok.items() if at <= i < at + len(part)}, words))
            at += len(part)
        return out

    def _new_only(self, rows: list[list[str]]) -> list[list[str]]:
        """Without the sentences that tell what one before them has told, when no sentence hangs on them."""
        said, out = list(self.lines), []
        for row in rows:
            kept = []
            for j, s in enumerate(row):
                plain = _CITE.sub("", s)
                if self._was_told(plain, [_CITE.sub("", x) for x in said]) and not (j + 1 < len(row) and _HANGS.match(row[j + 1])):
                    continue
                kept.append(s)
                if self.judge.judge(s):
                    said.append(s)
            out.append(kept)
        return out

    def _was_told(self, plain: str, before: list[str]) -> bool:
        stems, named = _stems(plain), set().union(*(_names("x " + x) for x in before))
        return any(_alike(stems, _stems(old)) or _told(plain, old, named) or _event_told(plain, old) or _term_told(plain, old) for old in before) or _told_in_some(plain, before, named)

    @staticmethod
    def _rows(said: str) -> list[list[str]]:
        """Its paragraphs, in sentences."""
        rows = []
        for p in re.split(r"\n\s*\n|\n(?=[A-Z\u201c])", _plain(said)):
            if p.strip() and not re.match(r"\s*(?:[-*\u2022]|\d+[.)])\s", p):
                rows.append([lean for s in sentences(_cited_first(p)) if (lean := _lean(s))])
        return rows

    async def checked(self, said: str, evidence: str, words: int, fresh: bool = True, weighs: bool = False) -> list[str]:
        """Its sentences that the pages bear out. The others are written once more, and then left out."""
        rows = self._rows(said)
        return self._kept(rows, await self.sure(rows, evidence), words, fresh, weighs)

    def _kept(self, rows: list[list[str]], ok: dict, words: int, fresh: bool = True, weighs: bool = False) -> list[str]:
        """The paragraphs of what is borne out, without what was said before and what hangs in the air then."""
        out, count, hole = [], 0, False
        for i, row in enumerate(rows):
            kept = []  # `hole` stays: "These scenarios assume ..." began a paragraph, and the scenarios were gone from the one before
            for j in range(len(row)):
                s = ok[i, j]
                cites = set(_CITE.findall(s))
                if _AGREE.search(s) and len(cites) < 2 or _ACCOUNT.search(s) and kept and cites <= set(_CITE.findall(kept[-1])):
                    s = ""  # "Another account states ... [4]" after a sentence of [4], or an agreement that no two pages show
                before = [_CITE.sub("", x) for x in self.lines] if fresh else []
                named = set().union(*(_names("x " + x) for x in before))  # also the name that a sentence begins with
                if s and fresh and (kept or out) and not cites and not _OWN.match(s) and not weighs:
                    s = ""  # in general words, and no page behind it
                if s and not weighs and any(_clashes(_CITE.sub("", s), old, self.judge.own) for old in before):
                    s = ""
                if s and any(_figures_told(_CITE.sub("", s), old, named) for old in before):
                    s = self.judge.judge(head) if (head := _head(s)) else ""
                stems = _stems(_CITE.sub("", s))
                known = fresh and (any(_alike(stems, old) for old in self.said) or any(_told(_CITE.sub("", s), old, named) or _event_told(_CITE.sub("", s), old) or _term_told(s, old) for old in before) or _told_in_some(_CITE.sub("", s), before, named))
                if known and not kept and j + 1 < len(row) and _HANGS.match(ok[i, j + 1]) and not any(_alike(stems, old) for old in self.said):
                    known = self._was_told(_CITE.sub("", s), [_CITE.sub("", x) for p in out for x in sentences(p)])  # "The treaty was ..." needs the sentence that says which; not twice in one part
                if not s or count > 1.5 * words or (hole or not i and not j) and (_HANGS.match(s) or _FROM_BEFORE.match(s)) or known:
                    hole = True
                    continue
                hole = False
                if kept and _within(_CITE.sub("", kept[-1]), _CITE.sub("", s)):
                    count -= len(kept[-1].split())
                    self.lines.remove(kept.pop())
                elif not kept and out and _within(_CITE.sub("", last := sentences(out[-1])[-1]), _CITE.sub("", s)) and last in self.lines:
                    count -= len(last.split())
                    self.lines.remove(last)
                    out[-1] = out[-1][: -len(last)].rstrip()
                    out = [p for p in out if p]
                self.said.append(stems)
                self.lines.append(s)
                kept.append(s)
                count += len(s.split())
            if len(kept) > 2 and _WRAPS.match(kept[-1]) and not _numbers(plain := _CITE.sub("", kept[-1])) and _names(plain) <= self.judge.own:
                self.lines.remove(kept.pop())  # "These developments show how ...": what was said already, in general words
            if kept and out and len(kept) == 1 and len(row) > 1:
                out[-1] += " " + kept[0]  # what is left of a paragraph is none
            elif kept:
                out.append(" ".join(kept))
        return out

    async def sure(self, rows: list[list[str]], evidence: str) -> dict[tuple[int, int], str]:
        """Each sentence as the pages bear it out, or "". Those that they do not are written once more, eight of them at most."""
        ok = {(i, j): self.judge.judge(s) for i, row in enumerate(rows) for j, s in enumerate(row)}
        lost = [at for at, s in ok.items() if not s and len(rows[at[0]][at[1]].split()) >= 5]
        wrong = [at for at in lost if not self.judge.foreign(rows[at[0]][at[1]])]  # what is from memory gets no better
        if len(wrong) > 8:  # first those that begin a paragraph, or that the next one hangs on: with them more would go
            wrong = sorted(sorted(wrong, key=lambda at: bool(at[1]) and not (at[1] + 1 < len(rows[at[0]]) and _HANGS.match(rows[at[0]][at[1] + 1])))[:8])
        if wrong and not self.stopping() and self.left() > CLOSING_S / 2:
            told = "\n".join(f"{k}. {rows[i][j]}" for k, (i, j) in enumerate(wrong, 1))
            better = _plain(await self.ask(AGAIN.format(subject=self.subject, rows=told, evidence=self.nearest([rows[i][j] for i, j in wrong]) or evidence, rules=self.rules), think=BRIEFLY))
            for m in re.finditer(r"^\s*(\d{1,2})(?:[.):]\s*|\s+)(.+)$", better, re.M):
                if 1 <= int(m[1]) <= len(wrong) and len(sentences(m[2])) == 1:
                    i, j = at = wrong[int(m[1]) - 1]
                    if len((old := _stems(rows[i][j])) & _stems(m[2])) >= 0.4 * len(old):  # not another fact in its place
                        ok[at] = self.judge.judge(_lean(_ended(m[2])))
        self.dropped += sum(not ok[at] for at in lost)
        return await self.read_again(ok)

    def nearest(self, wrong: list[str], each: int = 6) -> str:
        """The sentences of all pages that come closest to these, page by page: a tenth of the passages, so it takes seconds."""
        there = [(p.n, i, said, nums) for p in self.pages for i, (_, said, nums) in enumerate(p.sentences)]
        chosen: set[tuple[int, int]] = set()
        for s in wrong:
            stems, numbers = _stems(_CITE.sub("", s)), _numbers(_CITE.sub("", s))
            best = sorted(there, key=lambda t: -(len((stems - self.judge.subject) & t[2]) + 1.5 * len(numbers & t[3])))[:each]
            chosen |= {(n, i) for n, i, *_ in best}
        out = []
        for p in self.pages:
            if mine := sorted(i for n, i in chosen if n == p.n):
                out.append(f"[{p.n}] {p.ref.title}:\n" + "\n".join("- " + p.sentences[i][0][:420] for i in mine))
        return "\n\n".join(out)

    def apart(self, most: int = 6) -> str:
        """Pairs of sentences of two pages that speak of the same thing and have other figures. Without them, the discussion only
        told the story again; with them it can say that one page has $350 million and another $375 million (27 December)."""
        own = self.judge.subject
        rows = [(p.n, s, stems - own, nums - self.judge.own_numbers) for p in self.pages for s, stems, nums in p.sentences if 5 <= len(s.split()) <= 45 and nums]
        often = Counter(x for row in rows for x in row[2])

        def worth(stems: set[str]) -> float:
            return sum(math.log(1 + len(rows) / often[x]) for x in stems)

        pairs = []
        for i, a in enumerate(rows):
            for b in rows[i + 1 :]:
                if a[0] != b[0] and len(both := a[2] & b[2]) >= 2 and not a[3] <= b[3] and not b[3] <= a[3]:
                    pairs.append((worth(both) / math.sqrt(worth(a[2]) * worth(b[2])), a, b))
        out, used = [], set()
        for share, a, b in sorted(pairs, key=lambda x: -x[0]):
            if share < 0.33 or len(out) >= most:
                break
            if not used & {a[1], b[1]}:
                used |= {a[1], b[1]}
                out.append(f"- {a[1]} [{a[0]}] / {b[1]} [{b[0]}]")
        return "Sentences of two pages that may give different figures for the same thing. Use those that really do, name both figures and cite both pages; leave out the others:\n" + "\n".join(out) + "\n" if out else ""

    close_by = 0  # how many sentences of a source stand beside a statement; 0: two or three

    def beside(self, sentence: str) -> str:
        """The sentences of the cited pages that come closest to it. More of them made one reading last two minutes."""
        stems, numbers, out = _stems(_CITE.sub("", sentence)), _numbers(_CITE.sub("", sentence)), []
        cited = list(dict.fromkeys(int(n) for n in _CITE.findall(sentence)))
        for n in cited:
            rows = self.judge.by_n[n].sentences if n in self.judge.by_n else []
            worth = [len(stems & said) + 4 * len(numbers & nums) for _, said, nums in rows]  # where the number stands, above all
            best = sorted(sorted(range(len(rows)), key=lambda i: -worth[i])[: self.close_by or (3 if len(cited) == 1 else 2)])
            out.append(f"[{n}] " + " ... ".join(rows[i][0][:320] for i in best))
        return " ".join(out)

    async def polish(self, texts: list[str]) -> list[str]:
        """Mistakes of grammar, which the checks do not see and sometimes make ("Too wide opens cause aberrations", 27 December).
        Only the wording may change: a correction with another number, name or citation, or without its "not", is not taken."""
        rows = list(dict.fromkeys(s for t in texts for s in sentences(t) if len(s.split()) >= 4))
        new: dict[str, str] = {}
        for i in range(0, len(rows), 45):
            part = rows[i : i + 45]
            if self.stopping() or self.left() < 25:
                break
            said = await self.ask(POLISH.format(subject=self.subject, rows="\n".join(f"{k}. {s}" for k, s in enumerate(part, 1))), think=BRIEFLY)
            for m in re.finditer(r"^\W*(\d{1,2})[.):]\s*(.+)$", _plain(said), re.M):
                if 1 <= int(m[1]) <= len(part) and _same_facts(old := part[int(m[1]) - 1], better := " ".join(m[2].split())):
                    new[old] = better
        out = []
        for t in texts:
            for old in (s for s in sentences(t) if s in new):
                t = t.replace(old, new[old], 1)
            out.append(t)
        return out

    @staticmethod
    def _corrected(said: str, was: str) -> str:
        """What the check says of a statement, without the statement that it sometimes writes out first: "The canal ... . - none"."""
        plain = lambda x: re.sub(r"[^a-z0-9]+", "", _CITE.sub("", x).lower())  # noqa: E731
        # Not the dash of "85\u201395%": all before it was cut off, and "95% for conventional LIBs" was left (28 December).
        for m in re.finditer(r"\s*(?:(?<!\d)[\u2013\u2014]|[\u2013\u2014](?!\d)|->|\u2192|(?<=\s)-(?=\s))\s*", said):
            head = plain(said[: m.start()])
            if len(head) >= 20 and SequenceMatcher(None, head, plain(was)).ratio() >= 0.9:
                return said[m.end() :].strip()
        return said

    async def read_again(self, ok: dict) -> dict:
        """Words and numbers that stand on the page can still be put together wrongly: "a treaty signed in 1978" was signed in
        1977 and ratified in 1978 (27 December). So each sentence is compared once more with those of its source."""
        there = [at for at, s in ok.items() if s and _CITE.search(s)]
        for i in range(0, len(there), CHECK_ROWS):
            part = there[i : i + CHECK_ROWS]
            if self.stopping() or self.left() < CLOSING_S / 3:
                break
            rows = "\n".join(f"{k}. STATEMENT: {ok[at]}\n   SOURCES: {self.beside(ok[at])}" for k, at in enumerate(part, 1))
            for m in re.finditer(r"^\W*(\d{1,2})(?:[.):]\s*|\s+)(.+)$", _plain(await self.ask(CHECK.format(rows=rows), think=CHECK_THINK)), re.M):
                said = re.sub(r"^\W*(?:statement|corrected)\W+", "", m[2].strip(), flags=re.I)
                if not 1 <= int(m[1]) <= len(part):
                    continue
                at = part[int(m[1]) - 1]
                if re.match(r"\W*ok\b", said := self._corrected(said, ok[at]), re.I) or _letters(said) == _letters(ok[at]):
                    continue  # it wrote out what is right
                if m := _NOT_SUPPORTED.match(said):
                    said = said[m.end() :][:1].upper() + said[m.end() + 1 :] or "none"
                said = _no_addition(_no_remarks(said, ok[at]), ok[at])
                if not _CITE.search(said):
                    said = re.sub(r"\s*([.!?]?)$", lambda m, at=at: " " + "".join(f"[{n}]" for n in _CITE.findall(ok[at])) + (m[1] or "."), said, count=1)
                said = _ended(said)
                better = _lean(said) if len(sentences(said)) == 1 and not re.match(r"\W*none\b", said, re.I) and not _says_it_still(ok[at], said) and not _copied_out(said, ok[at]) else ""
                ok[at] = self.judge.judge(better) if better else ""
                self.corrected += 1
                self.dropped += not ok[at]
        return ok

    async def write(self) -> Paper | None:
        await self.tell("Planning the paper")
        await self.outline()
        steps = len(self.plan) + 3  # with the introduction, the discussion and the conclusion
        parts: list[Section] = []

        drafts: list[tuple[str, str]] = []
        for i, (heading, covers) in enumerate(self.plan, 1):
            if self.left() > CLOSING_S and not self.stopping():
                await self.tell(_section_words(heading, i, steps))
                drafts.append((heading, await self.written(heading, covers, 400)))
            if not self.answers and not self.stopping():
                raise PaperError("gpt-oss did not answer, so there is no paper. Try again in a moment.")
        if drafts and not self.stopping():
            await self.tell(CHECKING)
            for (heading, _), got in zip(drafts, await self.checked_all([(said, 400) for _, said in drafts]), strict=True):
                parts.append(Section(heading, got))
        # What fell away is made up for with what the pages say besides, first where most of a part went. Four rounds of it took as long
        # as all the rest and brought 370 words (28 December); a second one is for a paper that is still thin.
        for enough in (0.75, 0.5):
            count, lost = sum(_count(s.paragraphs) for s in parts), [s for s in parts if _count(s.paragraphs) < MIN_PART]
            full = count >= enough * (SHORTEST - 650)
            if self.stopping() or not count or full and (enough < 0.75 or not lost) or self.left() < CLOSING_S + 60:
                break
            thin, more = (lost if full else sorted(parts, key=lambda s: _count(s.paragraphs)))[:3], []
            for s in thin:
                whole = _count(s.paragraphs) < MIN_PART
                covers, words = dict(self.plan).get(s.heading, s.heading), 260 if whole else 160
                more.append((await self.written(s.heading, f"{covers}. {ANEW if whole else ONE_MORE}", words, "two" if whole else "one", only_new=not whole), words))
            added = await self.checked_all(more)
            for s, got in zip(thin, added, strict=True):
                s.paragraphs += got
            if not any(added):
                break
        parts = [s for s in parts if _count(s.paragraphs) >= MIN_PART]
        if self.stopping():
            return None
        for s in parts:
            s.paragraphs[0] = _begun(s.paragraphs[0])
        self.body = len(self.lines)
        written = "\n".join(p for s in parts for p in s.paragraphs)
        # Written when the rest is there, as authors do: written first, it said that the canal was "first conceived" in the 1880s,
        # and the next section had a survey of 1534 (27 December).
        opening = f"what {self.subject} is, for a reader who does not know it, why it matters, and in one last sentence what the paper goes through, in the order of its parts; no results yet"
        weighing = "where the pages agree, where they give different figures for the same thing and which says what, how far one can rely on them, and what stays open. It weighs what was said and does not tell it again. Differences are said with their figures, such as: The cost is given as $5 million [2] and as $7 million [4]"
        # How each part begins, and not the parts themselves: with 9,000 letters of them before it, it wrote them out once more as its
        # introduction, 6,600 letters in 25 s of the GPU (28 December).
        begin = "\n".join(f"- {s.heading}: {sentences(s.paragraphs[0])[0]}" for s in parts)
        got = await self.around([
            ("Introduction", opening, 200, f"The parts after it are written, and begin like this. Contradict nothing in them, and leave their details to them:\n{begin}\n" if parts else self.told()),
            ("Discussion", weighing, 320, (f"So far the paper says:\n{written[:8000]}\n" if written else "") + self.apart()),
        ], steps)  # fmt: skip
        parts = [Section(h, got[h]) for h in ("Introduction",) if h in got] + parts + [Section(h, got[h]) for h in ("Discussion",) if h in got]

        def rests() -> str:
            """As many as the references list: it said 8, and there were 7 (27 December). And what a reader has to know of them."""
            cited = [set(_CITE.findall(x)) for s in parts for p in s.paragraphs for x in sentences(p)]
            used = {int(n) for x in cited for n in x}
            return " ".join([f"This paper rests on the {len(used)} web pages in its references, read on {self.today}, and on nothing else; no books or journals were searched.", *_reliance([self.judge.by_n[n].ref.published for n in used], [len(x) for x in cited if x])])

        read = rests()
        if parts and parts[-1].heading == "Discussion":
            parts[-1].paragraphs.append(read)
        elif parts:
            parts.append(Section("Limits", [read]))
        abstract = ""
        if parts and not self.stopping():
            await self.tell(_section_words("Conclusion", steps, steps))
            end, abstract = await self.closing(parts)
            if _count(end) >= MIN_PART:
                parts.append(Section("Conclusion", end))
        now = rests()
        for s in parts:
            s.paragraphs = [now if p == read else p for p in s.paragraphs]
        if self.stopping():
            return None
        if sum(_count(s.paragraphs) for s in parts if s.heading != "Limits") < 250:
            raise PaperError(f"I read {len(self.pages)} pages, but they did not give enough for a research paper. Try a wider topic.")
        await self.tell("Reading it through once more")
        texts = iter(await self.polish([abstract, *(p for s in parts for p in s.paragraphs)]))
        abstract = next(texts)
        for s in parts:
            s.paragraphs = [next(texts) for _ in s.paragraphs]
        return None if self.stopping() else self.numbered(abstract, parts)

    def over(self, paragraphs: list[str]) -> _Writer:
        """The same writer, for a text on what it has written itself: that is the only page then."""
        mine = copy.copy(self)
        page = _Page(1, Reference(1, self.title, "", ""), [_CITE.sub("", p) for p in paragraphs])
        mine.pages, mine.judge = [page], _Judge([page], self.subject)
        return mine

    async def closing(self, parts: list[Section]) -> tuple[list[str], str]:
        """The conclusion and the abstract, from the paper and borne out by it, so without citations: held against the pages, one
        sentence was left. Both are checked together."""
        paragraphs = [p for s in parts for p in s.paragraphs]
        text = "\n\n".join(f"{s.heading}\n" + "\n".join(s.paragraphs) for s in parts)
        asked = CONCLUSION.format(title=self.title, subject=self.subject, text=text[:22000])
        end_said = await self.ask(asked)
        said = [_CITE.sub("", _plain(end_said))]
        if not self.stopping():
            await self.tell("Writing the abstract")
            # In the same conversation: the paper is read once, not twice.
            before = [Message("user", asked), Message("assistant", end_said)] if end_said else []
            prompt = ABSTRACT_NEXT if before else ABSTRACT.format(title=self.title, text=text[:22000])
            said.append(_CITE.sub("", _plain(await self.ask(prompt, before=before))))
        mine = self.over(paragraphs)
        mine.close_by = 7  # a sentence of the conclusion adds up several of the paper: beside three of them none held (28 December)
        end, short = ([lean for s in sentences(" ".join(x.split())) if (lean := _lean(s))] for x in [*said, ""][:2])
        ok = await mine.sure([end, *([s] for s in short)], text[:9000])
        kept = [x for j in range(len(end)) if (x := _tight(_CITE.sub("", ok[0, j])).strip())]
        whole = [_CITE.sub("", good) for i, s in enumerate(short, 1) if (good := ok[i, 0] or (mine.judge.judge(s, cites=False) if _OWN.match(s) else ""))]
        abstract = _tight(" ".join(" ".join(whole).split()))
        if len(abstract.split()) < 40:
            # The first sentence of each part, when the model's own does not hold.
            firsts: list[str] = []
            for s in parts:
                first = _CITE.sub("", sentences(s.paragraphs[0])[0]) if s.paragraphs and s.heading not in ("Limits", "Discussion") else ""
                if first and not any(_alike(_stems(first), _stems(x)) or _told(first, x) for x in firsts):
                    firsts.append(first)
            abstract = _tight(" ".join(" ".join(firsts).split()))
        abstract = _IT_DOES.sub("This paper ", abstract)  # its first sentence did not hold, and the next began with "It examines"
        return [" ".join(kept)] if kept else [], abstract

    def numbered(self, abstract: str, parts: list[Section]) -> Paper:
        """The references in the order in which they come, and only those that are cited."""
        order = list(dict.fromkeys(int(n) for s in parts for p in s.paragraphs for n in _CITE.findall(p)))
        new, spelled = {n: i for i, n in enumerate(order, 1)}, _Spelled(self.pages, self.subject + " " + self.title, [p for s in parts for p in s.paragraphs])
        abstract = _Spelled(self.pages, self.subject + " " + self.title, [abstract])(abstract)
        for s in parts:
            s.paragraphs = [spelled(_CITE.sub(lambda m: f"[{new[int(m[1])]}]", p)) for p in s.paragraphs]
        refs = [replace(self.judge.by_n[n].ref, n=i) for n, i in new.items()]
        return Paper(self.title, abstract, parts, refs, self.today, self.dropped)


_SELLS = re.compile(r"(?:(?:un(?:veil|lock|ravel|cover|mask)|explor|illuminat|navigat|decod|harness|reveal|discover|embrac|shap|charting|map)(?:p?ing)|delving into|a (?:deep dive|journey) into|the (?:power|promise) of)\s+", re.I)


def _sober(title: str) -> str:
    """ "James Webb Space Telescope: Unveiling the Early Universe" is a brochure; without its first word it is a paper."""
    head, colon, rest = title.partition(": ")
    if colon and (m := _SELLS.match(rest)) and len(rest[m.end() :].split()) >= 2:
        rest = rest[m.end() :]
        return f"{head}: {rest[:1].upper()}{rest[1:]}"
    return title


_POINTS_BACK = re.compile(r"^(?:In|At|During|By|On|With) (?:this|that|the same|these|those)\b[^,.]{0,40},\s+|^(?:However|Moreover|Furthermore|Additionally|In addition|Also|Similarly|Likewise|Meanwhile|Then|Later|Another example),\s+")


def _begun(paragraph: str) -> str:
    """A section does not begin with "In the same observing program": what that was fell away before it."""
    out = re.sub(r"^([^,.;:]{3,60}?)(?<!but) also (?=[a-z])", r"\1 ", _POINTS_BACK.sub("", paragraph))  # "The modal language also helped"
    return out[:1].upper() + out[1:]


def _reliance(published: list[str], cites: list[int]) -> list[str]:
    """How old the pages are, and how much stands on one of them alone: counted, not judged by a model."""
    out, years = [], sorted({y for x in published for y in re.findall(r"\b(?:19|20)\d\d\b", x or "")})
    bare = sum(not re.search(r"\b(?:19|20)\d\d\b", x or "") for x in published)
    if bare and years:
        out.append(f"The dated pages are from {years[0] if len(years) == 1 else f'{years[0]} to {years[-1]}'}; {bare} {'carries' if bare == 1 else 'carry'} no date.")
    elif bare:
        out.append("None of them carries a date.")
    elif years:
        out.append(f"They are from {years[0] if len(years) == 1 else f'{years[0]} to {years[-1]}'}.")
    alone = sum(n == 1 for n in cites)
    if len(cites) >= 10 and alone >= 0.5 * len(cites):
        out.append(f"Of its {len(cites)} statements with a source, {alone} stand on a single page and could not be checked against another.")
    return out


class _Spelled:
    """ "ASHPs" becomes "air-source heat pumps (ASHPs)" where it comes first, as the pages write it out themselves."""

    _SHORT = re.compile(r"(?<![\w(\u201c-])([A-Z][A-Z0-9]{1,5})(s?)(?![\w)-])")
    # Where "the" may stand before a common noun: not in "current the lithium-ion battery".
    _FREE = re.compile(r"(?:^|[.!?,;:](?:\s*\[\d+\])*|\b(?:of|in|on|by|for|with|to|from|and|or|as|at|that|than|into|between|through|is|are|was|were|has|had|while|when|because|which|where|if|but|form|forms))\s*$", re.I)

    def __init__(self, pages: list[_Page], own: str, texts: list[str]):
        self.known, whole = set(re.findall(r"\w+", own)), " ".join(texts)
        self.often = Counter(m[1] for m in self._SHORT.finditer(whole))
        self.long: dict[str, str] = {}
        self.article: set[str] = set()  # "the James Webb Space Telescope", but "JWST"
        for text in (t for p in pages for t in p.passages):
            for m in re.finditer(r"((?:[\w\u2019-]+\s+){2,8})\(\s*([A-Z][A-Z0-9]{1,5})(s?)\s*[);,]", text):
                if m[2] in self.often and m[2] not in self.long and (said := self._ends(m[1].split(), m[2], True)):
                    # A name keeps its capitals: no page writes "james webb space telescope", but they do write "air-source heat pumps".
                    low = " ".join("-".join(x if x.isupper() and len(x) > 1 or x[1:] != x[1:].lower() else x.lower() for x in w.split("-")) for w in said.split())
                    whole = " ".join(t for p in pages for t in p.passages)
                    self.long[m[2]] = said if low != said and low not in whole and whole.count(said) > 1 else low
                    if re.search(rf"\bthe {re.escape(said)}\b", whole, re.I) and self.long[m[2]] == said:
                        self.article.add(m[2])
                    self.long[m[2]] = self._one(self.long[m[2]], bool(m[3]), pages)

    @staticmethod
    def _one(long: str, many: bool, pages: list[_Page]) -> str:
        """ "electric vehicles (EVs)", and the text has "EV packs". Without that s only as the pages have it: "natural gas (LNG)"."""
        ways = [w for end, one in (("ies", "y"), ("s", ""), ("es", "")) if long.endswith(end) and not long.endswith("ss") for w in [long[: -len(end)] + one]]
        there = [w for w in ways if any(re.search(rf"(?<![\w-]){re.escape(w)}(?![\w-])", t, re.I) for p in pages for t in p.passages)]
        return there[0] if there else ways[0] if many and ways else long

    @staticmethod
    def _many(long: str) -> str:
        return long if long.endswith("s") else re.sub(r"(?<=[^aeiou])y$", "ie", long) + "s"

    @staticmethod
    def _ends(words: list[str], short: str, name: bool = False) -> str:
        """The last of the words, whose first letters are those of the short form: "of" and hyphens may lie between."""
        for i in range(len(words) - 1, -1, -1):
            parts = [x for w in words[i:] for x in w.split("-") if x]
            for told in (parts, [x for x in parts if x.lower() not in ("of", "the", "and", "for", "in", "to")]):
                if "".join(x[0] for x in told).upper() == short:
                    if name and all(w[0].isupper() or w in ("of", "the", "and", "for") for w in words[i:]):
                        return " ".join(words[i:])
                    return " ".join(w if w.isupper() and len(w) > 1 or w[1:] != w[1:].lower() else w.lower() for w in words[i:])
        return ""

    def __call__(self, said: str) -> str:
        def first(m: re.Match) -> str:
            short = m[1]
            if short in self.known or short not in self.long:
                return m[0]
            if re.match(r"[\u2019']", m.string[m.end() :]):
                return m[0]  # not "telescope (JWST)'s": the next one says what it is
            self.known.add(short)
            long = self._many(self.long[short]) if m[2] else self.long[short]
            if short in self.article and not m[2] and (long != long.lower() or self._FREE.search(m.string[: m.start()])) and not re.search(r"\b(?:the|an?|its|this)\s+(?:[\w-]+\s+)?$", m.string[: m.start()], re.I):
                long = "the " + long
            if not m.string[: m.start()].strip() or re.search(r"[.!?](?:\s*\[\d+\])*\s*$", m.string[: m.start()]):
                long = long[:1].upper() + long[1:]
            return f"{long} ({m[0]})" if self.often[short] > 1 else long

        for m in re.finditer(r"\(([A-Z][A-Z0-9]{1,5})s?\)", said):
            self.known.add(m[1])  # it is written out here
        return self._SHORT.sub(first, said)


def _count(paragraphs: list[str]) -> int:
    return sum(len(p.split()) for p in paragraphs)


async def write_paper(solver, subject: str, overview: str, sources, today, stopping: Callable[[], bool], progress=None) -> Paper | None:
    """`sources`: (host, title, address, date or None, the page's texts). None when it was stopped; PaperError says why there is
    no paper. `progress` gets a line for the bubble, and may be a coroutine."""
    if solver is None:
        raise PaperError(NOT_THERE)
    pages = _pages(sources)
    if len(pages) < LEAST:
        raise PaperError("I found too few pages with text about it for a research paper." if not pages else "Only one page about it had text to read, and that is too little for a research paper.")
    return await _Writer(solver, subject, overview, pages, today, stopping, progress).write()


# ------------------------------------------------------------------ into a document
IN_FRONT = "show theNote\nactivate\n"  # not while the user is typing somewhere else
NOTE = """on run argv
tell application "Notes"
set theNote to make new note with properties {body:(item 1 of argv)}
show theNote
activate
end tell
end run"""


def as_html(paper: Paper) -> str:
    """As Notes takes it: the first line is the name of the note."""
    tags, out = {"title": "h1", "heading": "h2"}, []
    for kind, words in paper.blocks():
        said, tag = html.escape(words), tags.get(kind, "div")
        out.append(("<div><br></div>" if kind == "heading" else "") + f"<{tag}>{said}</{tag}>" + ("<div><br></div>" if kind == "text" else ""))
    return "".join(out)


def write_docx(paper, path: Path) -> None:
    """A Word document in the form of its kind (documents.py). Never over a file that is there."""
    documents.write(paper.doc(), path, documents.styles_of(path.parent, paper.form), paper.form)


def _new_file(paper: Paper, folder: Path) -> Path:
    name = " ".join(re.sub(r"[/\\:*?\"<>|\x00-\x1f]", " ", paper.title).split()).strip(" .")[:80].strip() or paper.what.capitalize()
    for i in range(1, 100):
        path = folder / (f"{name}.docx" if i == 1 else f"{name} {i}.docx")
        try:
            write_docx(paper, path)
            return path
        except FileExistsError:
            continue
    raise PaperError(f"Documents has too many files called \u201c{name}\u201d.")


def new_note(page: str) -> bool:
    """A web page as a new note. It comes to the front, unless the user is typing somewhere."""
    try:
        done = subprocess.run(["/usr/bin/osascript", "-e", NOTE.replace(IN_FRONT, "") if fronting.in_use() else NOTE, page], capture_output=True, text=True, timeout=90)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


def _documents(paper: Paper, folder: Path) -> Path:
    try:
        return _new_file(paper, folder)
    except OSError:
        raise PaperError(f"The {paper.what} is written, but Tantis may not save it in Documents. Allow it in System Settings > Privacy & Security > Files and Folders.") from None


def _size(paper: Paper) -> str:
    """An essay or a letter has no sources."""
    return f"{paper.words:,} words" + (f", {len(paper.references)} sources" if paper.references else "")


def place(app: str, paper: Paper, folder: Path | None = None, instead: str | None = None, path: Path | None = None) -> str:
    """Into a new document or a new note (destination.py says which); what to tell the user. Google Docs is `put`'s. `instead`:
    why it is here and not elsewhere; `path`: the file in Documents, when it is written already. It waits for macOS: call it in
    a thread."""
    if sys.platform != "darwin":
        raise PaperError(f"A {paper.what} can only be put into a document on a Mac.")
    to, folder = destination.choose(app), folder or Path.home() / "Documents"
    name, bundle, other = to.name, to.bundle, to.instead if instead is None else instead
    size = _size(paper)
    if name == destination.NOTES:
        if new_note(paper.html()):
            also = f" It is also in Documents as \u201c{path.name}\u201d." if path else ""
            return f"The {paper.what} is in a new note ({size}).{other}{also}"
        name, bundle = "", ""  # macOS did not let Notes be asked: the paper is not lost for that
    path = path or _documents(paper, folder)
    try:
        opened = subprocess.run(["/usr/bin/open", *(["-g"] if fronting.in_use() else []), *(["-b", bundle] if bundle else []), str(path)], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        opened = False
    if not name:
        return f"Notes did not take the {paper.what}, so it is in Documents: \u201c{path.name}\u201d ({size}). Allow Notes in System Settings > Privacy & Security > Automation.{other}"
    if not opened:
        return f"{name} did not open the {paper.what}. It is in Documents: \u201c{path.name}\u201d ({size}).{other}"
    return f"The {paper.what} is open in {name}, and saved in Documents as \u201c{path.name}\u201d ({size}).{other}"


async def put(app: str, paper: Paper, docs=None, stopping: Callable[[], bool] = lambda: False, folder: Path | None = None) -> str:
    """`place`, and Google Docs too when there are hands for it (destination.google_docs). "" when it was stopped."""
    to = destination.choose(app, docs is not None)
    if to.name != destination.DOCS:
        return await asyncio.to_thread(place, app, paper, *([folder] if folder else []))
    folder = folder or Path.home() / "Documents"
    path = _documents(paper, folder)  # first: whatever happens to the paste, the text is there
    why = await docs.fill(paper.html().replace("<table>", '<table border="1" style="border-collapse:collapse">'), stopping)
    if stopping():
        return ""
    if not why:
        size = _size(paper)
        return f"The {paper.what} is in a new Google Docs document in your Google account, and saved in Documents as \u201c{path.name}\u201d ({size}).{to.instead}"
    if destination.asked_for_docs(app):  # it was asked for by name: why not comes first
        return f"{why} {await asyncio.to_thread(place, app, paper, folder, '', path)}"
    return await asyncio.to_thread(place, app, paper, folder, f"{to.instead} {why}", path)


def lines_for(app: str, paper: Paper) -> list[str]:
    """The same by the keyboard, for where `place` cannot be used: a new document, then the plain text. No headings, and slow."""
    name = destination.choose(app).name
    where = "note" if name == destination.NOTES else f"{name} document"
    return [f"open {quote(name)}", "press cmd+n", *type_lines(paper.text), f"done {quote(f'The research paper is in a new {where}')}"]


# ------------------------------------------------------------------ on the screen
@dataclass
class PaperWork:
    """A paper that is asked for: set on the brain (`paper`) before the task runs."""

    subject: str
    app: str = ""  # "Word", as the user said it
    progress: Callable | None = None
    kind: str = "research paper"  # or report, summary (reports.py)
    stage: str = "search"
    overview: str = ""
    read: list[tuple] = field(default_factory=list)  # as `write_paper` takes them
    thin: list[tuple] = field(default_factory=list)  # pages with hardly a fact in them (web.tells_little): only when there are no others
    poor: int = 0  # ... of the search now
    hosts: set[str] = field(default_factory=set)
    searches: int = 0
    opened: int = 0
    solver: object = None  # the model that writes it: it also says what the pages leave out
    looking: str = ""  # what the search now is for
    asked: bool = False  # what is missing
    more: int = 0  # pages about that
    docs: object = None  # fills a Google Docs document (destination.py), where that can be done
    size: int = 0  # of a report: how many words were asked for; 0: as many as is usual
    other: int = 0  # pages that were opened and are about somebody or something else
    others: list[tuple] = field(default_factory=list)  # ... kept until a page is about it: the name may be heard wrong
    source: Callable | None = None  # the app's hidden page: a search for a section that comes out thin (reports.py)
    pages: object = None  # asks for the pages all at once (page_fetch.py); None: the browser reads every one
    warming: object = None  # the task that loads the writer's model while the pages are read

    @property
    def want(self) -> int:
        return (5 if self.kind in ("summary", "outline") else WANT) + self.more

    @property
    def letters(self) -> tuple:
        """How much is kept of a page, when it is more than usual."""
        return (web.LONG,) if self.kind == "report" else ()

    @property
    def fewest(self) -> int:
        return 3 if self.kind in ("summary", "outline") else FEWEST

    def takes(self, page: tuple) -> bool:
        """Whether this page is about the subject; for a report. Is none of the first ones, the subject is written in another way
        than they do, and they are taken as they come."""
        if self.kind != "report" or self.others is None or is_about(self.subject, page[1], page[4]):
            return True
        self.others.append(page)
        self.other += 1
        if not self.read and len(self.others) >= STRANGE:
            self.read, self.others, self.other = self.others, None, 0
        return False


STRANGE = 4
# What a subject is asked about, and not what it is: a page on jazz need not say "history".
_ASPECT = _stems(
    "history origins origin future effects effect causes cause benefits types kinds importance impact role uses life work works career biography best latest newest new current state guide basics overview"
    " facts pros cons advantages disadvantages development evolution story meaning rise fall reasons comparison good great top modern today these days"
)


def is_about(subject: str, title: str, lines: list[str]) -> bool:
    """The page names the subject. 28 December, a report on a person: a thread on a figure of a TV series with the same first name and
    the page of somebody with a similar name were read for it. Up to two words have to stand together in one sentence or in the title;
    of a longer subject most of its words."""
    want = _stems(subject)
    want = (want - _ASPECT) or want
    if not want:
        return True
    rows = [_stems(title), *map(_stems, lines)]
    if len(want) <= 2:
        return any(want <= row for row in rows)
    return len(want & set().union(*rows)) >= 0.5 * len(want)


MISSING = """A reader asked for a {kind} about {subject}. These web pages were read for it:
{rows}

Which main part of {subject} would the reader miss, because none of these pages treats it? A main part is one that an encyclopedia has a chapter about in its article on {subject}: its history, its main kinds, how it works, what it led to. Accessories, spare parts, care, settings, prices and single models are none. Most often nothing is missing.
Answer with one line only, either
SEARCH: <three to seven words to search the web for that part, with the name of the subject>
or
NOTHING"""


async def missing(work: PaperWork, today, stopping) -> str:
    """What to search for once more; "" when the pages treat the main parts. One search gives pages that are alike: all five
    about jazz were about New Orleans, and the history of jazz ended in 1927 (27 December). The planner's 4B cannot tell."""
    rows = "\n".join(f"[{i}] {title}: " + " / ".join(" ".join(t.split())[:90] for t in texts[:14:2]) for i, (_, title, _, _, texts) in enumerate(work.read, 1))
    asks = _Writer(work.solver, work.subject, "", [], today, stopping, None)
    said = await asks.ask(MISSING.format(kind=work.kind, subject=work.subject, rows=rows), seconds=MISSING_S)
    m = re.search(r"^\W*SEARCH\W*:\s*(.+)$", said, re.M)
    words = " ".join(re.sub(r"[^\w\s'\u2019&.,+-]|https?\S*", " ", m[1].replace("\u2011", "-").replace("\u2013", "-")).split()).strip(" .,") if m else ""
    return words if 2 <= len(words.split()) <= 12 and len(words) <= 100 else ""


_DATED = re.compile(rf"\b(?:(?:{_MONTH}|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)\.? \d{{1,2}},? (?:19|20)\d\d|\d{{1,2}} (?:{_MONTH}) (?:19|20)\d\d|(?:19|20)\d\d-\d\d-\d\d)\b")


def page_date(texts: list[str]) -> str | None:
    """The date beside "Published" or "Updated", or one that stands by itself at the top."""
    top = [" ".join(str(t).split()) for t in texts[:80]]
    for i, t in enumerate(top):
        near = " ".join(top[i : i + 2]) if re.search(r"\b(?:published|updated|posted|last (?:modified|reviewed))\b", t, re.I) else t if len(t) <= 40 else ""
        if m := _DATED.search(near):
            return m[0]
    return None


async def _loaded(model) -> None:
    """The writer's model into memory while the pages load: 13 GB, which its first question waited for, with the GPU idle. One
    token is asked for. A model that cannot be had says so at its first real question."""
    with suppress(Exception):
        async for _ in model.stream([Message("user", "ok")], max_tokens=1):
            pass


class PaperSteps(Stages):
    """Part of Steps. It ends with `done` once the pages are read; the session writes the paper, when nothing is pressed any more
    and the user can go on working."""

    paper: PaperWork | None = None

    async def _paper_step(self) -> str:
        w = self.paper
        if w is None or self.cfg.guide or self.cfg.dry_run or self.page_text is None or w.stage == "over" or self._stopping():
            return ""
        if w.stage == "search":
            await self._does(f"Searching {search_engine.name_for(self)} for {w.subject}")
            return self._paper_search(w, w.subject)
        if w.stage == "results":
            if not await self._browser_came():
                w.stage = "over"
                return f"say {quote('No browser came to the front, so I could not look for pages.')}"
            line, said = await self._ai_overview()
            if line:  # unfolds it; then this is called again
                self._fresh_step()
                return line
            w.overview = w.overview or said
            await self._does("Looking through the results")
            if await self._results_in_front(exact=True):
                await self._paper_links(w)
        elif w.stage == "page":
            now = self._sources.now
            texts = (await self._page_sentences(*w.letters)).splitlines() if now is not None else []
            if texts:
                raw = await self.page_text()
                page = (now.host, now.title, now.url, page_date(raw[0]) if raw else None, texts)
                if w.takes(page):
                    few = web.tells_little(texts)
                    (w.thin if few else w.read).append(page)
                    w.poor += few
        if self._stopping():
            return ""
        late = self.clock.now() - self._started > self.cfg.max_seconds - WRITE_S - 120
        s = self._sources
        await self._paper_fetched(w, late)
        again = len(w.read) < w.fewest and w.searches < 2 and not late  # shops and forms: other words find other pages
        if len(w.read) < w.want and s.left and not (again and w.poor >= 2) and w.opened < (w.want + SPARE) * w.searches and not late:
            s.now, w.stage, w.opened = s.left.pop(0), "page", w.opened + 1
            await self._paper_says(w, f"Reading {min(len(w.read) + 1, w.want)} of {w.want}")
            self._fresh_step()
            return f"open {quote(s.now.url)}"
        if again:
            await self._does(f"Searching {search_engine.name_for(self)} for more pages")
            w.hosts = {r[0] for r in w.read}  # a shop may have a guide too
            return self._paper_search(w, f"{w.subject} explained")
        if w.solver is not None and not w.asked and len(w.read) >= LEAST and not late:
            w.asked = True
            await self._does("Checking what the pages leave out")
            if part := await missing(w, date.today(), self._stopping):
                await self._does(f"Searching {search_engine.name_for(self)} for {part}")
                w.more, w.hosts = MORE, {r[0] for r in w.read}  # a page that was found before but not read may be the one
                return self._paper_search(w, part)
            if self._stopping():
                return ""
        w.stage, self._sources = "over", None
        if w.pages is not None:
            await w.pages.close()
        w.read += w.thin[: max(0, w.fewest - len(w.read))]  # better than nothing
        if w.others and not w.read:
            w.read, w.other = w.others, 0
        self._log("paper_pages", read=len(w.read), thin=len(w.thin), other=w.other, opened=w.opened, overview=len(w.overview))
        if len(w.read) < LEAST:
            return f"say {quote(f'I found too few pages with text about it for a {w.kind}.')}"
        w.docs = destination.google_docs(self)
        await self._hands_off()  # 29 December: half a second later a touch of the mouse still ended the report, with all pages read
        return f"done {quote(f'Read {len(w.read)} pages for the {w.kind.split()[-1]}')}"

    async def _paper_fetched(self, w: PaperWork, late: bool) -> None:
        """The next pages that a plain request brought well are read already: the browser need not open them."""
        s = self._sources
        while w.pages is not None and len(w.read) < w.want and s.left and w.opened < (w.want + SPARE) * w.searches and not late and not self._stopping():
            link = s.left[0]
            got = await w.pages.get(link.url, self._searched, *w.letters)
            if got is None:
                return
            s.left.pop(0)
            w.opened += 1
            await self._paper_says(w, f"Reading {len(w.read) + 1} of {w.want}")
            page = (link.host, link.title, link.url, page_date(got[0]), got[1])
            if w.takes(page):
                w.read.append(page)

    def _paper_search(self, w: PaperWork, words: str) -> str:
        w.stage, w.searches, w.looking, w.poor = "results", w.searches + 1, words, 0
        self._sources, self._searched, self._overview_open = web.Sources(w.want), words, False
        self._fresh_step()
        return f"open {quote(google_search(words))}"

    async def _paper_links(self, w: PaperWork) -> None:
        s = self._sources
        for _ in range(4):  # the links come a moment after the picture
            self._reading = None
            frame = self.ring.newest()
            controls = (await self.whole_page(frame) if self.whole_page is not None else None) or await self._controls_now(frame) or []
            s.left = [x for x in web.result_links(controls) if x.host not in w.hosts and not is_results(x.url) and all(x.url != r[2] for r in [*w.thin, *(w.others or ())])]
            if len(s.left) >= FEWEST or self._stopping():
                break
            await asyncio.sleep(0.4)
        if w.pages is not None:  # now, not when the model has put them in order: it chooses among the first ten only
            w.pages.start([x.url for x in s.left[:10]])
        s.left = await web.in_order(self.provider, w.looking or w.subject, s.left)
        # Not before that: while Ollama loads one model, a question to the other waits (0.4 s became 3.9).
        if w.warming is None and getattr(w.solver, "vendor", "") == "ollama":
            w.warming = asyncio.create_task(_loaded(w.solver))
        if w.pages is not None:
            w.pages.start([x.url for x in s.left[: w.want + SPARE]])
        w.hosts |= {x.host for x in s.left}

    async def _paper_says(self, w: PaperWork, words: str) -> None:
        if w.progress is not None and inspect.isawaitable(told := w.progress(words)):
            await told


async def finish(work: PaperWork, solver, today, stopping, progress=None) -> str:
    """After the pages are read: written and put into its document; "" when it was stopped."""
    if work.kind == "research paper":
        paper = await write_paper(solver, work.subject, work.overview, work.read, today, stopping, progress)
    else:
        from .reports import write_report  # noqa: PLC0415 (it takes its checks from here)

        more = {"size": work.size, "other": work.other, "source": work.source} if work.kind == "report" else {}
        paper = await write_report(solver, work.kind, work.subject, work.overview, work.read, today, stopping, progress, **more)
    if paper is None or stopping():
        return ""
    to = destination.choose(work.app, work.docs is not None)
    if progress is not None and inspect.isawaitable(told := progress(f"Putting the {work.kind.split()[-1]} into " + ("a new note" if to.name == destination.NOTES else to.short))):
        await told
    said = await put(work.app, paper, work.docs, stopping)
    return f"{said} {paper.note}" if said and getattr(paper, "note", "") else said
