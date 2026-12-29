""" "Research camera apertures, open up a few websites, read them, summarize it, and put that into a new note."

25 December: one website was opened of the few that were asked for, one about old lenses, and its list of lenses went into the
note; asked for a definition with quotes of a few websites, none was opened. Now several results are opened by their address,
the text of each page is read, one or two sentences are copied from it, and a page that does not answer is left out. A quote
counts only when it stands on the page word for word. The steps on the screen are in steps.py (`_several`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import urlsplit

from ..plain_words import ordinary
from ..websites import of_an_engine
from .cards import name_of, stems
from .look import _ask
from .source_dates import changes, other_model, out_since, prompt_note, stale_words

USUAL, MOST = 3, 5  # websites to quote
SPARE = 3  # more are opened when some do not answer
READ_CHARS = 5200  # of one page, for a small model
LONG = 12_000  # ... for a report, which gpt-oss writes. 28 December: at 5,200, eight pages gave it 7,000 words in all
LOAD_S = 9.0
LEAST_TEXT = 300  # letters: less is a page that is loading, or hides its text

_N = {"couple": 2, "two": 2, "three": 3, "four": 4, "five": 5, "six": 5}
_PLACES = r"(?:web\s?sites?|places(?:\s+online)?|spots(?:\s+online)?|references|publications|resources|articles\s+online|web\s?pages?|sites|pages|sources|articles)"
_SEVERAL = re.compile(
    rf"\b(?<!how )(?P<n>an?\s+few|a\s+couple(?:\s+of)?|a\s+bunch\s+of|an?\s+(?:good\s+|small\s+|large\s+)?(?:number|handful|variety|range|set|selection|mix|collection|array|series|host|batch|multitude)\s+of|lots\s+of|a\s+lot\s+of|plenty\s+of|numerous|diverse|several|some|multiple|many|various|different|more\s+than\s+one|two|three|four|five|six|[2-9]|other|actual|real)\s+"
    rf"(?:(?:different|other|good|reliable|trusted|real|actual|separate|various|more|web|internet|reputable|credible|major|popular|well-known|of\s+the|online|top|best|news|educational|or\s+(?:three|four|five|more))\s+)*{_PLACES}\b", re.I)  # fmt: skip
_PLURAL = re.compile(r"\b(?:use|using|open(?:\s+up)?|read|visit|check|go\s+(?:in)?to|go\s+through|look\s+(?:at|through)|from|on|quote)\s+(?:web\s?sites|web\s?pages|sources|articles)\b", re.I)
_WANTS = re.compile(r"\b(?:research\w*|find|look(?:ing)?\s+(?:up|for|into)|search|read|quot\w+|cit\w+|summar\w+|definitions?|information|info|facts?|compare|overview|rundown|gist|insights?|details|sum\s+up|learn|explain|tell\s+me|what|how|why|who|when)\b", re.I)
_NOT_THE_WEB = re.compile(
    r"\bpages?\s+(?:of|in|from)\s+(?:the|this|my|a)\b|\b(?:close|print|bookmark|block|quit)\b|\b(?:scroll|turn)\b.{{0,20}}\bpages\b|\byou\s?tube\b", re.I)  # fmt: skip


_THESE = re.compile(rf"\b(?:my|this|these|those|current|open)\s+(?:\w+\s+)?{_PLACES}\b", re.I)  # those that are open


def wants_several(task: str) -> int:
    """How many websites the facts are to come from; 0 when the user did not ask for several."""
    said = " ".join(task.split())
    if len(said) > 500 or _NOT_THE_WEB.search(said) or not _WANTS.search(said):
        return 0
    if m := _SEVERAL.search(said):
        word = m["n"].lower().split()
        n = next((int(w) if w.isdigit() else _N[w] for w in word if w.isdigit() or w in _N), USUAL)
        return max(2, min(MOST, n))
    return USUAL if _PLURAL.search(said) and not _THESE.search(said) else 0


_HOW = re.compile(rf"\b(?:{_PLACES}|website|webpage|research(?!\s+(?:papers?|stud\w+|center|centre|methods?|institute|lab\w*))|information|info|summary|quotes?|online|sources?)\b", re.I)


def subject_only(words: str) -> str:
    """The search words without how it is to be done: "camera aperture websites" brought up a site by that name."""
    words = re.sub(rf"\s*\b(?:on|from|in|using|with|across|at)\s+(?:{_SEVERAL.pattern.replace('?P<n>', '?:')})", " ", words, flags=re.I)
    kept = re.sub(r"^(?:about|on|for|of)\s+|\s+(?:about|on|for|of|from|and)$", "", " ".join(_HOW.sub(" ", words).split()), flags=re.I)
    return kept if len(re.findall(r"\w{2,}", kept)) else words


@dataclass
class Source:
    title: str
    url: str
    quotes: list[str] = field(default_factory=list)
    copied: bool = True  # word for word from the page's text
    texts: list[str] = field(default_factory=list, repr=False)  # the page's, for its date and whether the thing is out

    @property
    def host(self) -> str:
        return (urlsplit(self.url).hostname or "").removeprefix("www.").removeprefix("en.")

    @property
    def name(self) -> str:
        """ "Adobe (adobe.com)": the part of the title that is the site's own name, beside its address."""
        label = re.sub(r"[^a-z0-9]", "", self.host.rsplit(".", 1)[0].lower())
        for part in reversed(re.split(r"\s+[|\u2013\u2014\u00b7:-]\s+|\s*[|]\s*", self.title)[1:]):
            small = re.sub(r"[^a-z0-9]", "", part.lower())
            if 1 < len(small) <= 40 and (small in label or label in small):
                return f"{part.strip()} ({self.host})"
        return self.host


@dataclass
class Sources:
    want: int
    left: list[Source] = field(default_factory=list)  # still to open, the best first
    every: list[Source] = field(default_factory=list)  # all that Google listed: a shop that sells it says that it is out
    found: list[Source] = field(default_factory=list)
    now: Source | None = None  # the page that is opening
    opened: int = 0
    page: bool = False  # "research ...": Google's AI Overview first, then these, and a page of detail (research_page.py)
    overview: str = ""
    before: set[str] = field(default_factory=set)  # the texts of the page before: tabs and bookmarks are no page that has loaded


_NO_PAGE = re.compile(
    r"(?:^|\.)(?:google|gstatic|googleusercontent|googleadservices|doubleclick|youtube|youtu|bing|facebook|instagram|tiktok|pinterest|twitter|x|linkedin|amazon|ebay|walmart|etsy|spotify|duckduckgo|duck|ecosia|startpage|qwant|kagi)\.[a-z.]+$|\binsideduckduckgo\b|^(?:help|support|accounts?|login|careers|jobs)\.", re.I
)
_AD = re.compile(r"\bsponsored\b|^ad\b|\bwhy this ad\b", re.I)


_ADDRESS_ONLY = re.compile(r"(?:https?://)?(?:[\w-]+\.)+[a-z]{2,}(?:[/\u203a]\S*)?", re.I)


def result_links(controls: list[dict]) -> list[Source]:
    """The websites on Google's page, from top to bottom, one page of each; no ads, videos, shops or Google's own links."""
    out, hosts, bare = [], set(), {}
    for el in sorted((el for el in controls if el.get("role") == "AXLink" and isinstance(el.get("y"), int)), key=lambda el: el["y"]):
        url, name = str(el.get("url") or ""), " ".join(name_of(el).split())
        parts = urlsplit(url)
        host = (parts.hostname or "").removeprefix("www.")
        if parts.scheme not in ("http", "https") or not host or _NO_PAGE.search(host) or of_an_engine(url) or _AD.search(name) or "/aclk" in url or parts.path.lower().endswith((".pdf", ".doc", ".docx", ".zip")):
            continue
        title = re.split(r"\s+(?:https?://|www\.)|\s+\u203a", name)[0].strip()
        if _ADDRESS_ONLY.fullmatch(title):
            # DuckDuckGo has a link with the address over the one with the title. 29 December: a report named its sources "https://www.example.com".
            if host not in hosts:
                hosts.add(host)
                bare[host] = len(out)
                out.append(Source(host, url))
            continue
        if host in bare and len(re.findall(r"[^\W\d_]", title)) >= 6 and out[bare[host]].url == url:
            out[bare.pop(host)] = Source(title[:160], url)
            continue
        if len(re.findall(r"[^\W\d_]", title)) < 6 or host in hosts or len(url) > 1500 or re.fullmatch(r"\W*(?:read more|more|translate this page|cached|jump to.*)\W*", title, re.I):
            continue
        hosts.add(host)
        out.append(Source(title[:160], url))
    return out


def _names_there(words: str, *said: str) -> tuple[list[str], list[str]]:
    """(the parts of the name in `words`, those that a title or an address has)."""
    there, run = stems(" ".join(said)), re.sub(r"[\W_]+", "", " ".join(said).lower())
    parts = [w for w in re.findall(r"[^\W_]+(?:-[^\W_]*\d[^\W_]*)*", words) if (w[:1].isupper() or re.search(r"\d", w)) and stems(w)]  # not "The"
    has = lambda w: w.split("-")[0].lower() in run if _code(w) else bool(stems(w) & there) or len(w) > 2 and w.lower() in run  # noqa: E731  ("corvoframe.example")
    return parts, [w for w in parts if has(w)]


def _code(word: str) -> bool:
    return len(re.findall(r"\d", word)) >= 3 and len(word) >= 5 and re.search(r"[A-Za-z]", word) is not None


def bears_out(words: str, *said: str) -> bool:
    """Whether a page's title or address (`said`) shows that it is about `words`. A name has to be there: half of its words, half
    of those that are no English ("Orvane Automatic" is not every automatic watch), and each model number ("AirPot 9 review" for
    the Halden AirPot 9). A long part number ("KX0151-88B") may be left out, not be another one. Without a name, half of the words."""
    names, has = _names_there(words, *said)
    if names:
        numbers = [w for w in names if re.search(r"\d", w) and not _code(w)]
        codes = [w for w in names if _code(w)]
        shapes = {re.sub(r"\d", "0", re.sub(r"[a-z]", "a", w.split("-")[0].lower())) for w in codes}
        other = [w for w in re.findall(r"[^\W_]+", " ".join(said)) if re.sub(r"\d", "0", re.sub(r"[a-z]", "a", w.lower())) in shapes]
        rare = [w for w in names if not re.search(r"\d", w) and not ordinary(w)]
        rest = [w for w in names if w not in codes]
        if any(w not in has for w in numbers) or codes and other and not set(codes) & set(has):
            return False
        return 2 * sum(w in has for w in rare) >= len(rare) and (not rare or rare[-1] in has) and (2 * sum(w in has for w in rest) >= len(rest) if rest else set(codes) <= set(has))
    want, there, run = stems(words), stems(" ".join(said)), re.sub(r"[\W_]+", "", " ".join(said).lower())
    return not want or 2 * sum(w in there or len(w) > 2 and w in run for w in want) >= len(want)


def says_most(words: str, *said: str) -> int:
    """How many parts of the name a title or an address has: the page of the very model before one about all of them."""
    return len(_names_there(words, *said)[1])


ORDER_PROMPT = """The user asked: "{task}"
These are results of a web search:
{rows}
Which of them are pages with text that explains or answers this? Leave out shops, tools, videos, forums' front pages, and sites that are about something else. Reply with only their numbers, the best first, with commas between them."""


async def in_order(provider, task: str, links: list[Source]) -> list[Source]:
    """The best first, as the model puts them by their titles. Those it leaves out come last: it may be too strict."""
    links = links[:10]
    if len(links) < 2:
        return links
    rows = "\n".join(f"{i}. {s.title} ({s.host})" for i, s in enumerate(links, 1))
    said = await _ask(provider, ORDER_PROMPT.format(task=" ".join(task.split())[:400], rows=rows), None, 40)
    picked = list(dict.fromkeys(int(n) for n in re.findall(r"\d+", said) if 1 <= int(n) <= len(links)))
    return [links[n - 1] for n in picked] + [s for i, s in enumerate(links, 1) if i not in picked]


def paragraphs(texts: list[str]) -> list[str]:
    """The page's text in whole sentences: a link or a bold word in one of them comes as a piece by itself."""
    out, now = [], ""
    for t in (" ".join(t.split()) for t in texts):
        if not t:
            continue
        if now and len(now) < 60 and not re.search(r"[,;(\-]$|\b(?:the|a|an|of|and|or|to|in|is|are|by|with|for|as|that)$", now, re.I) and re.match(r"[A-Z\d\u201c\"]", t) and len(t) > 25:
            out.append(now)  # a heading, a button
            now = ""
        now = f"{now}{'' if not now or re.match(r'[,.;:!?)]', t) else ' '}{t}"
        if re.search(r"[.!?][\"\u201d')\]]*$", now) and len(now) > 30 or len(now) > 900:
            out.append(now)
            now = ""
    return [*out, now] if now else out


SHOP_SHARE = 0.12  # of the sentences on a page
_SHOP = re.compile(
    r"[$\u20ac\u00a3]\s?\d[\d,.]*+(?!\s?(?:[mb]illion|trillion|bn|[mk]\b))|\b(?:add to (?:cart|bag|wish ?list)|free (?:\S+ )?(?:shipping|delivery)|(?:in|out of) stock|sort by|checkout|your cart|apr|per month|original price|sale price|qualifying purchase|select all"
    r"|must contain|log ?in|sign ?(?:in|up)|start course|your profile|you agree|\d+ posts|uploaded by|likes this)\b",
    re.I,
)
_TO_YOU = re.compile(r"\W*(?:get|learn|explore|discover|shop|find|see|read|click|join|create|select|choose|filter|browse|buy|save|start|watch|share|thanks|where|what|how|which|do|can|is|are)\b", re.I)
_SAYS = re.compile(r"\b(?:can|could|will|would|may|might|do|became|began|took|gave|led|grew|won|built|made|is|are|was|were|ha[sd]|have|\w{3,}(?:ed|s))\b")


def tells_little(lines: list[str]) -> bool:
    """A page that has hardly a sentence of fact: a shop's list, a form, a support page, a chat in a forum. 28 December: a summary of
    Sony cameras was to be written from five of them, and nothing of it held. Every one of 50 good pages of earlier documents
    has twelve such sentences or more. A page in another language is not judged."""
    said = [s for line in lines for s in re.split(r"(?<=[.!?])\s+", line) if s.strip()]
    if sum(bool(_SHOP.search(s)) for s in said) > SHOP_SHARE * len(said):
        return True
    words = re.findall(r"[^\W\d_]+", " ".join(said).lower())
    if len(words) >= 40 and sum(w in ("the", "of", "and", "to", "for", "with") for w in words) < 0.04 * len(words):
        return False
    facts = [
        s for s in said
        if 8 <= len(s.split()) <= 45 and re.search(r"[.!][\"\u201d')\]]*$", s) and _SAYS.search(s) and not _SHOP.search(s) and not _TO_YOU.match(s) and not re.search(r"\b(?:I|I['\u2019]m|I['\u2019]ve|my|me)\b", s)
    ]  # fmt: skip
    return len(facts) < 10


def worth_reading(texts: list[str], subject: str, most: int = READ_CHARS) -> str:
    """The parts of a page that are about the subject, in their order, `most` letters: as much as a small model reads."""
    lines, want = paragraphs(texts), stems(subject)
    share = [len(want & stems(line)) + (len(line) > 80) + bool(re.search(r"\b(?:is|are|means|refers to|called|defined)\b", line)) for line in lines]
    left, keep = most, set()
    for i in sorted(range(len(lines)), key=lambda i: (-share[i], i)):
        if not want & stems(lines[i]) or left <= 0:
            continue
        for j in (i, i + 1):
            if j < len(lines) and j not in keep and len(lines[j]) > 25:
                keep.add(j)
                left -= len(lines[j])
    return "\n".join(lines[i][:900] for i in sorted(keep))[: most + 900]


QUOTE_PROMPT = """The user asked: "{task}"
This is text from the web page "{title}":
---
{text}
---
Copy from it the one or two sentences that tell the most about {subject}, word for word, each on its own line. Change nothing and add nothing. If this page is about something else, or only sells or lists things, reply only: none."""


def _letters(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", s.lower())


# 26 December, Wikipedia: "equal to: A r e a = \u03c0 ( D) = \u03c0 ( f N)": the text of a drawn formula is no sentence.
# Single letters and signs in a row, "E = m c 2"; the commas of "Vitamins A, B, C, D and E" make it a list.
_FORMULA = re.compile(r"(?:(?<!\S)(?=\S)[^\w\s,;]*\w?[^\w\s,;]*(?:\s+|$)){4,}")


def _drawn(line: str) -> bool:
    beside = r"\w[^\w\s]*(?:\s+[^\w\s]*\w[^\w\s]*){%d}"  # "2 + 2 = 4" has no two of them side by side
    return any(re.search(beside % (1 if "=" in m[0] else 3), m[0]) for m in _FORMULA.finditer(line))


def really_there(said: str, texts: list[str]) -> list[str]:
    """Those lines of the model that stand on the page word for word."""
    page, out = _letters(" ".join(texts)), []
    for line in said.splitlines():
        line = re.sub(r"^\s*(?:[-*\u2022]|\d+[.)])\s+", "", line).strip().strip("\"\u201c\u201d").strip()
        if 25 <= len(line) <= 500 and len(line.split()) >= 5 and not _drawn(line) and _letters(line) in page and not any(_letters(line) in _letters(o) for o in out):
            out.append(line)
    return out[:2]


async def quotes_of(provider, task: str, subject: str, source: Source, texts: list[str]) -> list[str]:
    text = worth_reading(texts, subject)
    if len(text) < 60:
        return []
    said = await _ask(provider, QUOTE_PROMPT.format(task=" ".join(task.split())[:300], title=source.title, text=text, subject=subject), None, 220, 25.0, lines=True)
    # 26 December: what was said of the iPhone 18 and the Air 2 went into a note on the 18 Pro Max.
    return [q for q in really_there(said, texts) if not other_model(q, subject)]


SUM_PROMPT = """These sentences are from {n} websites, about {subject}:
{quotes}
{dates}Write from them alone a summary of one to three short sentences, in your own words. Reply with only the summary."""


async def written_up(provider, subject: str, found: list[Source], every: list[Source] | tuple = (), today: date | None = None) -> str:
    """The heading, a short summary, and what each website says, with its name."""
    rows, today = [f"- {q}" for s in found for q in s.quotes], today or date.today()
    known = [*found, *(s for s in every if s not in found and out_since(s, today, subject))]
    said = " ".join((await _ask(provider, SUM_PROMPT.format(dates=prompt_note(known, today, subject) + "\n" if changes(subject, today) else "", n=len(found), subject=subject, quotes="\n".join(rows)), None, 160, 20.0, lines=True)).split()).strip(" \"")
    said = "" if re.match(r"\W*none\b", said, re.I) else said[:700]
    # "The upcoming iPhone 18 Pro Max", three months after it came out: such a sentence is left out.
    said = " ".join(p for p in re.split(r"(?<=[.!?])\s+(?=[A-Z\d\"\u201c])", said) if not stale_words(p, known, today, subject))
    out = [subject[:1].upper() + subject[1:]]
    if said:
        out.append(said)
    for s in found:
        out.append("- " + (" ".join(f"\u201c{q}\u201d" for q in s.quotes) if s.copied else " ".join(s.quotes)) + f" \u2014 {s.name}")
    return "\n".join(out)
