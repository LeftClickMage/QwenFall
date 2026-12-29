""" "Research the new Aldora kettle": a good page about it, for a note or for Word.

26 December, the owner: "take what the AI says, and then look at websites ... not only fact check but add new information that
isn't there. Generate a detailed summary, not just a simple 3 bullet points." So the page is built on Google's AI Overview, the
websites are held against it, and what they say beyond it comes in a part of its own. Without an overview the websites are all.

The model that writes is small. It gets one short step at a time (facts of one page, headings, one part), and what it writes counts
sentence by sentence: a number, a date or a name that does not stand in the fact it comes from takes the sentence away. Where too
little is left, the checked facts stand there themselves, so there is a page also when the model fails or the time is short.
"""

from __future__ import annotations

import asyncio
import html
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from difflib import get_close_matches

from .. import documents
from . import noted
from .cards import stems
from .look import _ask
from .source_dates import changes, is_rumour, other_model, out_since, prompt_note, stale_words
from .sources import worth_reading
from .writing import type_lines

WEBSITES = 4  # that are read for one page
ROOM_S = 90.0  # for all calls together
CALL_S = 25.0
SOLVER_S = 150.0
MOST_SOURCES = 5
FACTS_EACH = 8  # of one website
MAIN_WORDS, NEW_WORDS, LEAST_WORDS = 330, 240, 60
PARTS = 5

_SPLIT = re.compile(r"(?<=[.!?])[\"\u201d')\]]*\s+(?=[\"\u201c'(]?[A-Z\d$\u20ac\u00a3])")
_SHORT = re.compile(r"(?:\b(?:Dr|Mr|Mrs|Ms|Prof|St|No|vs|approx|c|ca|Inc|Ltd|Co|Corp|Jr|Sr|Fig|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)|\b[A-Z]|\be\.g|\bi\.e|\bU\.S|\bU\.K)\.$")
_NUMBER = re.compile(r"(?<![^\W\d_])\d+(?:[.,:]\d+)*")
_IN_WORDS = {w: str(n) for n, w in enumerate("two three four five six seven eight nine ten eleven twelve".split(), 2)}
_NAME = re.compile(r"\b[A-Z][^\W_]*(?:[-'\u2019][^\W_]+)*")
_NOT = re.compile(r"\b(?:not|no|never|without|cannot|neither|nor|lacks?|fails? to|unable)\b|n['\u2019]t\b", re.I)
# What says nothing of the subject.
_FILLER = re.compile(
    r"\bas an ai\b|\blanguage model\b|\b(?:in (?:conclusion|summary)|to (?:summarize|sum up)|all in all)\b|\bit(?:'s| is) (?:important|worth|essential|crucial) (?:to|noting|mentioning)\b|\b(?:the|these|this|given|provided) (?:facts?|text|page|section|note|article|website|overview|information)s? "
    r"(?:above |below |provided |given )?(?:states?|says?|mentions?|provides?|describes?|shows?|covers?|does|do|is|are)\b|\b(?:click|subscribe|sign up|read more|learn more|cookies|newsletter|affiliate|commission)\b|\bwhether you(?:'re| are)\b|\blook no further\b|\bgame[- ]changer\b"
    r"|\b(?:i|we) (?:cannot|can't|hope|recommend)\b",
    re.I,
)
_LEAD_IN = re.compile(r"^(?:overall|additionally|furthermore|moreover|in addition|also|notably|importantly|finally|interestingly|besides|meanwhile|however|therefore|thus|consequently|as a result),?\s+", re.I)
_AHEAD = re.compile(r"\b(?:upcoming|rumou?r(?:s|ed)?|leak(?:s|er|ed)?|(?:is|are) expected to|expected to (?:be|get|launch|arrive|feature)|will (?:be|get|have|feature|launch|arrive|come)|reportedly|unannounced|yet to be (?:released|announced))\b", re.I)
_IS_OUT = re.compile(r"\b(?:(?:was|were|has been|have been|is|are) (?:officially )?(?:released|launched|announced|introduced|unveiled|available|on sale|out now)|went on sale|came out|(?:released|launched|available) (?:on|in|since)|costs?|starts? at|now sells?)\b", re.I)
_STARTERS = frozenset(
    "a an the this that these those it its he she they his her their there here in on at by for from with within under over after before during since until while when where which who what how if as and but or so both each every all "
    "most many some several few one two three another other its such only even more less about around between through along according compared unlike like instead today now currently early late later earlier although though because despite "
    "not no you your users people buyers owners reviewers critics experts researchers scientists customers testers prices sizes models versions first second third then once given using made built known also".split()
)


@dataclass
class Fact:
    """A sentence that stands somewhere, and where. No host: Google's overview."""

    text: str
    hosts: list[str] = field(default_factory=list)
    confirmed: list[str] = field(default_factory=list)  # the websites that say it too


@dataclass
class Page:
    title: str
    intro: str
    parts: list[tuple[str, str]]  # heading, text
    sources: list[str]
    calls: int = 0
    took: float = 0.0
    what = "page"
    form = documents.REPORT

    def doc(self) -> documents.Doc:
        out: list = [documents.Text(self.intro)]
        for head, body in self.parts:
            out += [documents.Heading(head), documents.Text(body)]
        if self.sources:
            out += [documents.Heading("Sources"), *(documents.Text(x) for x in self.sources)]
        return documents.Doc(self.title, "", out)

    def html(self) -> str:
        def tag(name: str, said: str) -> str:
            return "".join(f"<{name}>{html.escape(row)}</{name}>" for row in said.splitlines() if row.strip())

        out = [tag("h1", self.title), tag("div", self.intro)]
        for head, body in self.parts:
            out += [tag("h2", head), tag("div", body)]
        if self.sources:
            out += [tag("h2", "Sources"), *(tag("div", x) for x in self.sources)]
        return "".join(out)

    @property
    def text(self) -> str:
        """No "- " and no "*" in it: Word makes a list of its own of those, and of all lines after them."""
        rows = [self.title, self.intro]
        for head, body in self.parts:
            rows += ["", head, body]
        if self.sources:
            rows += ["", "Sources", *self.sources]
        return "\n".join(r for i, r in enumerate(rows) if r or i > 1)

    @property
    def words(self) -> int:
        return len(self.text.split())

    def lines(self, asks: bool = False) -> list[str]:
        """The page as commands for an empty note or document. The title ends with a real Return: Notes gives everything after a
        line break inside typed text the big letters of the title. `asks`: the user is asked before each line with a Return in
        it. One paragraph of 600 words is no page, so the breaks stay, and there are as few lines as can be."""
        if asks:
            return type_lines(self.text)
        title, _, rest = self.text.partition("\n")
        return [*type_lines(title), "press return", *type_lines(rest)]


_BUTTON = re.compile(r"\W*(?:menu|home|search|sign (?:in|up|out)|log ?(?:in|out)|share|save|print|subscribe|skip to (?:main )?content|advertisement|comments?|contents|(?:see|read|show|view) (?:more|all|less)|next|previous|close|table of contents|buy now|add to cart)\W*", re.I)


def page_sentences(texts: list[str]) -> list[str]:
    """The page without its menus, buttons and tabs."""
    pieces = noted._without_menus(noted._pieces([t for t in texts if not _BUTTON.fullmatch(t)]))
    return [s for p in noted._sentences(pieces) for s in sentences(p)]


# ---------------------------------------------------------------- what stands where
def sentences(text: str) -> list[str]:
    out: list[str] = []
    for row in text.splitlines():
        row = " ".join(re.sub(r"^\s*(?:[-*\u2022]|\d{1,2}[.)]|#+)\s+", "", row).replace("**", "").split())
        part = ""
        for piece in _SPLIT.split(row):
            part = f"{part} {piece}".strip()
            if not _SHORT.search(part):
                out.append(part)
                part = ""
        if part:
            out.append(part)
    return out


def _numbers(text: str, subject: str = "") -> set[str]:
    """ "$1,299.00" is 1299; "three" is 3. Not the 18 of "iPhone 18", when that is the subject; "18 hours" is one."""
    for name in re.finditer(r"([^\W\d_]+)\s+(\d+)\b", subject):
        text = re.sub(rf"\b{name[1]}\s+{name[2]}\b", name[1], text, flags=re.I)
    out = set()
    for n in _NUMBER.findall(text):
        n = re.sub(r",(?=\d{3}\b)", "", n)
        out.add(re.sub(r"\.0+$", "", n))
    return out | {_IN_WORDS[w] for w in re.findall(r"[a-z]+", text.lower()) if w in _IN_WORDS}


def _words(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", text.lower()))


def _bare(word: str) -> str:
    return re.sub(r"['\u2019]s?$", "", word.lower())


def _names(text: str) -> list[str]:
    """The names in it. The first word counts when another name follows it, or when it is no usual one."""
    found = list(_NAME.finditer(text))
    out = []
    for i, m in enumerate(found):
        word = _bare(m[0])
        first = not text[: m.start()].strip(" \"\u201c'(") or text[: m.start()].rstrip()[-1:] in ".!?:"
        if word == "i" or first and (word in _STARTERS or not (i + 1 < len(found) and found[i + 1].start() == m.end() + 1)):
            continue
        out.append(word)
    return out


def stands(line: str, facts: list[str], subject: str = "") -> bool:
    """Its numbers and names are those of the facts; each number in a fact that speaks of the same; no "not" more or less."""
    if len(line.split()) < 5 or len(line) > 420 or _FILLER.search(line):
        return False
    there = _words(" ".join([subject, *facts]))
    if any(p not in there and p.rstrip("s") not in there for n in _names(line) for p in re.findall(r"[^\W_]+", n)):
        return False
    about, mine = stems(subject), stems(line)
    rows = [(f, stems(f), _numbers(f)) for f in facts]
    for n in _numbers(line, subject):
        if not any(n in ns and (mine & s) - about - {n} for _, s, ns in rows):
            return False
    # "... to explore the unique underwater environment of this remarkable body of water": most of it is nowhere.
    if len(mine & (about | set().union(*(s for _, s, _ in rows)))) < 0.55 * len(mine):
        return False
    best = max(rows, key=lambda r: len(mine & r[1]), default=None)
    if best is None or len((mine & best[1]) - about) < 2:
        return False
    near = [f for f, s, _ in rows if len(mine & s) >= 0.6 * len(mine & best[1])]
    return any(bool(_NOT.search(line)) == bool(_NOT.search(f)) for f in near)


def _alike(a: str, b: str) -> bool:
    x, y = stems(a), stems(b)
    if not x or not y:
        return a == b
    shared = len(x & y) / min(len(x), len(y))
    return shared >= 0.8 and _numbers(a) <= _numbers(b) | _numbers(a) & _numbers(b) or shared >= 0.6 and _numbers(a) == _numbers(b)


def confirms(claim: str, said: str, subject: str = "") -> bool:
    """That sentence of a website says the same as the claim: all of its numbers, and most of its words."""
    about = stems(subject)
    mine, theirs, numbers = stems(claim) - about, stems(said), _numbers(claim, subject)
    # "... in 1908 by a teacher, and has no enemies there": that "no" is about something else.
    same = " ".join(c for c in re.split(r"[,;]\s", said) if mine & stems(c))
    if not mine or not numbers <= _numbers(said, subject) or bool(_NOT.search(claim)) != bool(_NOT.search(same)):
        return False
    return len(mine & theirs) >= (0.4 if numbers else 0.6) * len(mine)


_UNIT = re.compile(r"(?P<a>[$\u20ac\u00a3])?\s?(?P<n>\d+(?:[.,]\d+)*)\s?-?(?P<b>%|[^\W\d_]+)?")
_NO_UNIT = frozenset("and or to in on of the a for with at by is are was from per as than but while".split())


def _measures(text: str) -> dict[str, set[str]]:
    """{"hour": {"12"}, "$": {"129"}}: what can be held against the same of somebody else."""
    out: dict[str, set[str]] = {}
    for m in _UNIT.finditer(text):
        unit = m["a"] or (m["b"] or "").lower().rstrip("s")
        if unit and unit not in _NO_UNIT:
            out.setdefault(unit, set()).update(_numbers(m["n"]))
    return out


def against(claim: str, said: str, subject: str = "") -> bool:
    """They speak of the same and give another number for it. The model has the last word on that (`_differences`)."""
    about = stems(subject)
    one, other = _measures(claim), _measures(said)
    if not any(one[u] and other[u] and not one[u] & other[u] for u in one.keys() & other.keys()):
        return False
    aside = about | one.keys() | other.keys()
    mine, theirs = ({w for w in stems(t) if not w.isdigit() and w not in _IN_WORDS} - aside for t in (claim, said))
    return len(mine & theirs) >= max(1, 0.34 * min(len(mine), len(theirs)))


def spelled(subject: str, text: str) -> str:
    """The subject was spoken: "Brimo desk lamp" is a BRYMO there. Only a word that stands nowhere is changed, to a name that is near."""
    there, count = _words(text), {}
    for m in _NAME.finditer(text):
        name = re.sub(r"['\u2019]s?$", "", m[0])
        count[name] = count.get(name, 0) + 1
    names = {n.lower(): n for n in sorted(count, key=count.get) if count[n] > 1}

    def right(m: re.Match) -> str:
        low = m[0].lower()
        near = [] if low in there or low.rstrip("s") in there or low + "s" in there or len(low) < 4 else get_close_matches(low, names, 1, 0.75)
        return names[near[0]] if near else m[0]

    return re.sub(r"[^\W\d_]+", right, subject)


# ---------------------------------------------------------------- the steps
FACTS_PROMPT = """This is text from the web page "{title}" ({host}{date}). Today is {today}.
---
{text}
---
Write down the {n} facts in it that tell the most about {subject}: numbers, prices, dates, what it is, how it works, what is good and bad, causes and results. Each fact on its own line, as one full sentence that can be understood by itself and names what it speaks of. Copy every number and name exactly. No opinions on the page itself, no advertising. If the page is about something else, reply only: none."""

INTRO_PROMPT = """These are facts about {subject}:
{facts}
{dates}Write two or three short, full sentences that say what it is, from these facts alone. Copy every number and name exactly. Reply with only the sentences."""

HEADS_PROMPT = """A page about {subject} is to have {n} parts. These are its facts:
{facts}
Give each part a heading of one to four words that fits this subject, and the numbers of the facts that belong in it. Use every number once. Reply with one line for each part: the heading, a colon, the numbers."""

PART_PROMPT = """Write the part "{head}" of a page about {subject}. Its facts:
{facts}
Write {n} to {m} words in full sentences that follow from each other, with all of these facts and nothing else. Copy every number and name exactly. No heading, no list, no introduction, no conclusion. Reply with only the text."""

DIFFERENT_PROMPT = """Pairs of statements about {subject}:
{pairs}
In which pairs do A and B contradict each other, so that both cannot be true? Different models, sizes, years or conditions are no contradiction. Reply with only the numbers of those pairs, or none."""

WHOLE_PROMPT = """Write a page about {subject} from these facts alone. Today is {today}.
{dates}{facts}
Form: first two or three sentences that say what it is. Then three to five parts, each with a line "## Heading" that fits the subject and 80 to 130 words in full sentences. Use all facts. Copy every number, date and name exactly. Add nothing that is not in the facts, no list, no conclusion, no word about these instructions."""


class _Writer:
    """The calls to the model, one after the other, within the time, and none after a stop."""

    def __init__(self, provider, stopping: Callable[[], bool], room: float):
        self.provider, self.stopping, self.began = provider, stopping, time.monotonic()
        self.until, self.calls = self.began + room, 0

    async def says(self, words: str) -> None:
        """What it is at, for the bubble: `write_page` puts the brain's own here."""

    def left(self) -> float:
        return self.until - time.monotonic()

    async def ask(self, prompt: str, tokens: int, limit: float = CALL_S, provider=None) -> str:
        """The answer; "" when the time is up. A stop raises _Stopped at once, also in the middle of an answer."""
        if self.stopping():
            raise _Stopped
        if self.left() < 2.0:
            return ""
        self.calls += 1
        call = asyncio.ensure_future(_ask(provider or self.provider, prompt, None, tokens, min(limit, self.left()), lines=True))
        try:
            while not call.done():
                await asyncio.wait({call}, timeout=0.1)
                if self.stopping():
                    raise _Stopped
            return call.result()
        finally:
            call.cancel()


class _Stopped(Exception):
    pass


def _numbered(facts: list[str]) -> str:
    return "\n".join(f"{i}. {f}" for i, f in enumerate(facts, 1))


def _by_itself(line: str) -> bool:
    """ "It also weighs 2 kg" says nothing without the sentence before it, and "we" are not who writes here."""
    return not re.match(r"(?:we|our|i|my|you|it|its|this|these|those|they|their|he|she|his|her|that|both|here|there|such|but|and|so|then|also|or)\b", line, re.I) and line[-1:] in ".!\"\u201d)"


async def _facts_of(w: _Writer, subject: str, source, today) -> list[Fact]:
    host, title, date, texts = source
    whole = page_sentences(texts)
    text = worth_reading(whole, subject)
    if len(text) < 80:
        return []
    said = await w.ask(FACTS_PROMPT.format(title=" ".join(title.split())[:140], host=host, date=f", {_day(date)}" if date else "", today=_day(today), text=text, subject=subject, n=FACTS_EACH), 420)
    if re.match(r"\W*none\b\W*$", said, re.I):
        return []
    out = [line for line in sentences(said) if stands(line, whole, subject) and _by_itself(line)]
    if len(out) < 3:  # no answer, or made up: the page's own sentences
        want = stems(subject)
        own = [s for s in sentences(text) if 8 <= len(s.split()) <= 45 and _by_itself(s) and want & stems(s) and not _FILLER.search(s)]
        out += sorted(own, key=lambda s: (-bool(_numbers(s)) - len(want & stems(s)), own.index(s)))[: FACTS_EACH - len(out)]
    return [Fact(line, [host]) for line in out[:FACTS_EACH] if not other_model(line, subject)]


def _day(date) -> str:
    return f"{date:%-d %B %Y}" if hasattr(date, "strftime") else str(date or "")


def _without_old_news(claims: list[Fact], found: list[Fact], today, subject: str, out: bool) -> tuple[list[Fact], list[Fact]]:
    """26 December: "the upcoming iPhone", of one that was sold since September: the websites were of before. When anything says
    that it is out, what others expected of it goes; and always what was expected for a day that has passed."""
    out = out or any(_IS_OUT.search(f.text) and not _AHEAD.search(f.text) for f in claims)

    def stays(f: Fact) -> bool:
        return not (out and (_AHEAD.search(f.text) or is_rumour(f.text)) or stale_words(f.text, [], today, subject))

    return [f for f in claims if stays(f)], [f for f in found if stays(f)]


def _once(facts: list[Fact]) -> list[Fact]:
    out: list[Fact] = []
    for f in facts:
        if same := next((o for o in out if _alike(f.text, o.text)), None):
            same.hosts += [h for h in f.hosts if h not in same.hosts]
        else:
            out.append(f)
    return out


async def _differences(w: _Writer, subject: str, claims: list[Fact], said: list[tuple[str, str]]) -> list[tuple[Fact, str, str]]:
    """(claim, host, what it says instead), one for each claim at most."""
    pairs = []
    for c in claims:
        rows = [(h, s) for h, s in said if not c.confirmed and against(c.text, s, subject)]
        if rows:
            pairs.append((c, *max(rows, key=lambda r: len(stems(c.text) & stems(r[1])))))
    pairs = pairs[:6]
    if not pairs:
        return []
    rows = "\n".join(f"{i}. A: {c.text}\n   B: {s}" for i, (c, _, s) in enumerate(pairs, 1))
    answer = await w.ask(DIFFERENT_PROMPT.format(subject=subject, pairs=rows), 24, 15.0)
    return [pairs[int(n) - 1] for n in dict.fromkeys(re.findall(r"\d+", answer)) if 0 < int(n) <= len(pairs)]


def _written(said: str, facts: list[str], subject: str, before: list[str]) -> list[str]:
    """The sentences that count, each once in the whole page."""
    out: list[str] = []
    for line in sentences(said):
        line = _LEAD_IN.sub("", line)
        line = line[:1].upper() + line[1:]
        if line[-1:] in ".!?\"\u201d)" and stands(line, facts, subject) and not any(_alike(line, b) for b in [*before, *out]):
            out.append(line)
    return out


def _whole(kept: list[str], facts: list[str]) -> list[str]:
    """... and the facts that the model left out, as they stand."""
    return kept + [f for f in facts if not any(_alike(f, k) or _numbers(f) and _numbers(f) <= _numbers(k) and len(stems(f) & stems(k)) >= 0.5 * len(stems(f)) for k in kept)]


async def _heads(w: _Writer, subject: str, facts: list[str]) -> list[tuple[str, list[str]]]:
    n = max(2, min(PARTS, len(facts) // 3))
    if len(facts) < 5:
        return [("What is known", facts)] if facts else []
    said = await w.ask(HEADS_PROMPT.format(subject=subject, n=n, facts=_numbered(facts)), 140)
    parts: list[tuple[str, list[int]]] = []
    used: set[int] = set()
    for row in re.split(r"\n|(?<=\d)\s*;\s*", said):
        row = re.sub(r"^\W*(?:\d+[.)]\s*)?(?:(?:heading|part)\s*\d*\s*[-:.]\s*)?", "", row, flags=re.I)
        if not (m := re.match(r"\W*(?P<head>[^:\d][^:]{1,60}?)\W*:\s*(?P<of>\d[\d,\s and]*)", row)):
            continue
        of = [i - 1 for i in dict.fromkeys(map(int, re.findall(r"\d+", m["of"]))) if 0 < i <= len(facts) and i - 1 not in used]
        head = m["head"].strip(" *#\"")
        if of and head and len(head.split()) <= 7 and len(parts) < PARTS and not _numbers(head) - _numbers(" ".join(facts)):
            parts.append((head[:1].upper() + head[1:], of))
            used |= set(of)
    if not parts:
        size = -(-len(facts) // 2)
        return [("Overview", facts[:size]), ("Details", facts[size:])]
    for i in range(len(facts)):  # left out: where the most of its words are
        if i not in used:
            max(parts, key=lambda p: len(stems(facts[i]) & stems(" ".join([p[0], *(facts[j] for j in p[1])]))))[1].append(i)
    alone = [p for p in parts if len(p[1]) > 1] or parts
    for head_of in [p for p in parts if p not in alone]:  # one sentence is no part
        max(alone, key=lambda p, h=head_of: len(stems(facts[h[1][0]]) & stems(" ".join(facts[j] for j in p[1]))))[1].extend(head_of[1])
    return [(head, [facts[j] for j in of]) for head, of in alone]


def _clipped(text: str, most: int = 10) -> str:
    words = text.rstrip(".").split()
    return " ".join(words[:most]) + ("\u2026" if len(words) > most else "")


def _split_whole(said: str) -> tuple[str, list[tuple[str, str]]]:
    first, *rest = re.split(r"^#+\s*(?=\S)|^\*\*(?=[^*\n]{2,60}\*\*\s*$)", said, flags=re.M)
    return first, [(head.strip(" *#:"), body) for head, _, body in (r.partition("\n") for r in rest)]


async def write_page(provider, subject: str, overview: str, sources: list[tuple], today, stopping: Callable[[], bool], room: float | None = None, solver=None, known: list | tuple = (), says=None) -> Page | None:
    """`sources`: (host, title, its date or None, the texts of the page). `room`: seconds for all of it. `solver`: a bigger model,
    which then writes the page in one go. `known`: the results as sources.Source, also those that were not read: a shop
    that sells the thing says that it is out (source_dates.py). `says` gets a few words for each part of it. None after a stop, and when nothing with substance is there."""
    began = time.monotonic()
    w = _Writer(provider, stopping, room or ROOM_S + (SOLVER_S if solver else 0.0))
    w.says = says or w.says
    try:
        everything = " ".join([overview, *(t for _, title, _, texts in sources for t in (title, *texts))])
        page = await _page(w, spelled(" ".join(subject.split()).strip(" ."), everything), overview, sources[:MOST_SOURCES], today, solver, list(known))
    except _Stopped:
        return None
    if page is not None:
        page.calls, page.took = w.calls, time.monotonic() - began
    return page


async def _page(w: _Writer, subject: str, overview: str, sources: list[tuple], today, solver, known: list) -> Page | None:
    out = any(out_since(s, today, subject) for s in known)
    dates = prompt_note(known, today, subject) + "\n" if known and changes(subject, today) else ""

    def fresh(lines: list[str]) -> list[str]:
        return [s for s in lines if not stale_words(s, known, today, subject)]

    claims = _once([Fact(s) for s in sentences(overview) if len(s.split()) >= 5 and not _FILLER.search(s)])
    found: list[Fact] = []
    await w.says("Picking out the facts")
    for source in sources:
        found += await _facts_of(w, subject, source, today)
    claims, found = _without_old_news(claims, found, today, subject, out)

    # Held against each other: the sentences of the pages themselves count, not only the facts taken from them.
    said = [(host, s) for host, _, _, texts in sources for s in page_sentences(texts)]
    for c in claims:
        c.confirmed = list(dict.fromkeys(h for h, s in said if confirms(c.text, s, subject)))
    await w.says("Checking the facts")
    apart = await _differences(w, subject, claims, [(f.hosts[0], f.text) for f in found])
    disputed = {id(c) for c, _, _ in apart}
    of_apart = {s for _, _, s in apart}
    new = _once([f for f in found if f.text not in of_apart and not any(_alike(f.text, c.text) or confirms(c.text, f.text, subject) for c in claims)])

    # The overview comes first, and what the websites add stands apart, with their names. An overview of two lines is one fact more.
    of_claims = [c for c in claims if id(c) not in disputed]
    apart_too = sum(len(c.text.split()) for c in of_claims) >= LEAST_WORDS
    main, words = [], 0
    for f in of_claims if apart_too else [*of_claims, *new]:
        if words < MAIN_WORDS + (0 if apart_too else NEW_WORDS):
            main.append(f)
            words += len(f.text.split())
    beyond, room_for = new if apart_too else [], MAIN_WORDS + NEW_WORDS - words
    if sum(len(f.text.split()) for f in [*main, *beyond]) < LEAST_WORDS:
        return None

    facts = [f.text for f in main]
    await w.says("Writing the summary")
    intro, parts = "", []
    if solver is not None:
        whole = await w.ask(WHOLE_PROMPT.format(subject=subject, today=_day(today), dates=dates, facts=_numbered(facts)), 5000, SOLVER_S, solver)
        first, rest = _split_whole(whole)
        kept = fresh(_written(first, facts, subject, []))
        so_far = list(kept)
        for head, body in rest:
            lines = fresh(_written(body, facts, subject, so_far))
            so_far += lines
            if lines and head and len(head.split()) <= 8:
                parts.append((head, " ".join(lines)))
        if len(parts) >= 2 and kept and sum(len(s.split()) for s in so_far) >= 0.5 * words:
            intro = " ".join(kept[:3])
            if rest := _whole(so_far, facts)[len(so_far) :]:
                parts.append(("More about it", " ".join(rest)))
        else:
            parts = []
    if not parts:
        said_first = fresh(_written(await w.ask(INTRO_PROMPT.format(subject=subject, dates=dates, facts=_numbered(facts[:4])), 150), facts, subject, []))[:3]
        intro = " ".join(said_first or [f for f in facts if re.search(r"\b(?:is|are|was|were|makes?)\b", f)][:2] or facts[:2])
        before = sentences(intro)
        for head, own in await _heads(w, subject, _whole(before, facts)[len(before) :]):
            size = sum(len(f.split()) for f in own)
            text = await w.ask(PART_PROMPT.format(head=head, subject=subject, facts=_numbered(own), n=max(40, size), m=max(70, round(1.4 * size))), 420)
            lines = [s for s in _whole(fresh(_written(text, own, subject, before)), own) if s not in before]
            before += lines
            if lines:
                parts.append((head, " ".join(lines)))

    if beyond:
        rows, words = [], 0
        for host in dict.fromkeys(f.hosts[0] for f in beyond):
            own = [f for f in beyond if f.hosts[0] == host]
            take = []
            for f in own:
                if words < room_for:
                    take.append(f.text)
                    words += len(f.text.split())
            if take:
                rows.append(f"{host}: {' '.join(take)}")
        parts.append(("What the websites add", "\n".join(rows)))
    if apart:
        parts.append(("Where they disagree", "\n".join(f"Google's AI Overview says \u201c{c.text}\u201d {host} says \u201c{s}\u201d" for c, host, s in apart)))
    open_ = [c for c in claims if not c.confirmed and id(c) not in disputed and any(c is m for m in main)]
    if claims and len(open_) == len([c for c in claims if id(c) not in disputed]):
        parts.append(("Not confirmed", "No website that I read confirms what comes from Google's AI Overview."))
    elif open_:
        listed = "; ".join(f"\u201c{_clipped(c.text)}\u201d" for c in open_[:3])
        more = f"; and {len(open_) - 3} more" if len(open_) > 3 else ""
        parts.append(("Not confirmed", f"Only Google's AI Overview says this: {listed}{more}."))
    used = {h for f in [*main, *beyond] for h in f.hosts} | {h for c in claims for h in c.confirmed} | {h for _, h, _ in apart}
    rows = ["Google's AI Overview"] if claims else []
    for host, title, date, _ in sources:
        if host in used:
            rows.append(f"{host}: {' '.join(title.split())[:120]}" + (f" ({_day(date)})" if date else ""))
    return Page(subject[:1].upper() + subject[1:], intro, parts, rows)
