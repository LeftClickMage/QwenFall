""" "Open a website about the new Sony camera": a search, and one of its pages that is about that.

26 December: no rule read it, and the small model wrote `open "https://sony.com"`, the front page of the brand.
The words decide it, so code reads them; steps.py searches, picks a result and opens it (`_open_about`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlsplit

from .said_before import points, points_here
from .wordings import casual, without_reasons


@dataclass(frozen=True)
class PageAbout:
    words: str  # what the page is to be about, as said
    site: str = ""  # "the Wikipedia page about": from that site alone


# Sites that are named for their pages. Shops and video sites are not here: their requests go as before.
_SITES = {
    name: re.sub(r"^the |[^a-z0-9]", "", name)
    for name in (
        "wikipedia|reddit|the verge|wired|bbc|cnn|npr|reuters|ap news|the new york times|new york times|the guardian|ars technica|techcrunch"
        "|engadget|cnet|gsmarena|dpreview|petapixel|britannica|medium|forbes|ign|polygon|national geographic|healthline|webmd|mayo clinic|imdb"
        "|github|stack overflow|espn|yelp|khan academy"
    ).split("|")
} | {"new york times": "nytimes", "the new york times": "nytimes"}
_SITE = rf"(?:{'|'.join(sorted((re.escape(n) for n in _SITES), key=len, reverse=True))}|[a-z0-9-]+\.(?:com|org|net|edu|gov|io))"
_NO_PAGES = r"(?:you ?tube|amazon|ebay|walmart|etsy|facebook|instagram|tiktok|pinterest|twitter|linkedin|spotify|google (?!search)\w+)"

_LEAD = (
    r"(?:(?:hey|ok(?:ay)?|so|um+|uh+|yo|now|also|and|please|just|actually|tantis)[\s,]+)*"
    r"(?:(?:in|on|using) (?:safari|zen(?: browser)?|my browser|the browser)[\s,]+)?"
    r"(?:(?:can|could|would|will) you |i(?: want| need| would like|'d like)(?: you)? to |let(?:'s| me see) )?(?:(?:please|just|also|now|go ahead and) )*"
    r"(?:open (?:up )?(?:safari|zen(?: browser)?|(?:a |the )?new tab|my browser) (?:and |then |and then )(?:(?:please|just) )?)?"
)
_VERB = r"(?:open(?: up)?|pull up|bring up|find|show|get|load(?: up)?|go to|take me to|give me|look (?:up|for)|search(?: up| for)?|locate|retrieve|display|access|fetch|grab|launch|visit|check(?: out)?|see|read|view|browse(?: to| for)?|navigate to|bring me(?: to)?|direct me to|track down|hunt down|pick(?: out)?|choose|select|discover|seek(?: out)?|identify|hit me with|hook me up with|i(?: want| need| would like|'d like)(?: to (?:see|read))?)"
_NOUN = r"(?:web ?site|web ?page|web site|web page|news article|news story|article|blog post|blog|page|site)"
_ADJ = r"(?:(?:good|nice|decent|reliable|quick|short|long|interesting|random|news|informative|helpful|detailed|simple|web|online) )*"
_ABOUT = (
    r"(?:about|on|regarding|covering|concerning|talking about|all about|that(?:'s| is| talks| talks all)? about|which is about|related to|discussing|explaining|describing|detailing|featuring|dedicated to|focus(?:ed|ing) on"
    r"|(?:that (?:has|covers|explains|describes|discusses)|with)(?: (?:some|more|the|all|all the|good))?(?: (?:info(?:rmation)?|details?|facts|news|stuff) (?:about|on|for|regarding))?"
    r"|for(?= the (?:new|newest|latest|upcoming)\b))"
)
_REQUEST = re.compile(
    rf"{_LEAD}{_VERB}(?: me| us)?(?: up)? (?P<det>a|an|some|one|another|any|the) (?:new tab (?:with|to) (?:a |an )?)?{_ADJ}"
    rf"(?:(?P<pre>{_SITE}|{_NO_PAGES}) )?{_ADJ}{_NOUN}"
    rf"(?: (?:on|from|at|in) (?P<mid>{_SITE}|{_NO_PAGES}|[\w-]+'s (?:web ?site|site)))?"
    rf" {_ABOUT} (?P<topic>.+)",
    re.I,
)
# "A Nintendo article" is about it. "A Nintendo website" may be Nintendo's own, "a free movie website" a kind of site: not read here.
_ARTICLE = re.compile(rf"{_LEAD}{_VERB}(?: me| us)?(?: up)? (?:an?|some|one|another|any) {_ADJ}(?P<topic>\S.*?) (?:news )?(?:article|blog post|news story)", re.I)
_NO_TOPIC = re.compile(rf"(?:{_SITE}|{_NO_PAGES}|new|different|other|next|previous|last|full|whole|free|recent|latest|best|top|random|google|magazine|newspaper|old|saved|bookmarked)", re.I)
_TAIL = re.compile(
    r"(?:,? (?:please|for me|thanks|thank you|real quick|right now|quickly|if you can)"
    r"| (?:in|on) (?:safari|zen(?: browser)?|chrome|helium|firefox|(?:a |the )?new tab|this window|this tab|my browser|the browser|google|the (?:web|internet))| online"
    r"|,? so (?:that )?(?:i|we) can (?:read|see|learn about) (?:it|them|more))$",
    re.I,
)
_FROM = re.compile(rf" (?:on|from|over on) (?:(?P<site>{_SITE}|{_NO_PAGES})(?: (?:web ?site|site))?|(?-i:(?P<brand>[A-Z][\w&-]*))(?:'s)? (?:web ?site|site))$", re.I)
# More to do with it, or somewhere else than the web: not one page to open and leave.
_MORE = re.compile(
    r"\b(?:and|then)\s+(?:then\s+|also\s+)?(?:tell|open|summari[sz]e|read|put|make|write|save|copy|send|give|scroll|click|bookmark|add|find|show|explain|quote"
    r"|translate|play|e-?mail|text|take|paste|compare|research|look|search|go|close|watch|print|share|download|let)\b"
    r"|[,;:]\s*(?:and|then)\b|\b(?:in|into|to) (?:(?:a|my|the|this) )?(?:new )?(?:note|notes|document|doc|word|pages app|finder)\b"
    r"|\b(?:in|on) (?:you ?tube|(?:this|the) (?:page|site|website|document|book|pdf))\b|\bwebsite about\b",
    re.I,
)
# Something of theirs, or on the screen: not words to search for.
_HERE = re.compile(
    r"(?:it|this|that|them|these|those|him|her)$|(?:my|our|your)\b|what (?:i|we|you)\b|the (?:left|right|top|bottom|screen|side|same (?:thing|one))\b"
    r"|(?:this|that|these|those|the current) (?:video|page|site|website|article|tab|song|channel|email|message|file|document|photo|picture)\b",
    re.I,
)
# A second sentence, not the dot of "Mr." or "vs.".
_SENTENCE = re.compile(r"(?<!\bmr)(?<!\bmrs)(?<!\bms)(?<!\bdr)(?<!\bst)(?<!\bjr)(?<!\bsr)(?<!\bvs)(?<!\bmt)(?<![ .][a-z])[.!?]+\s+\S", re.I)


def page_about(request: str) -> PageAbout | None:
    """What one page is to be about, when the whole request asks to open such a page. Several ("websites") are sources.py's."""
    text = " ".join(request.replace("\u2019", "'").split()).rstrip(" .!?")
    if len(text) > 200 or '"' in text or points(text) or points_here(text):
        return None  # "... the matte box you recommended": the session has put the name there (said_before.py), or nobody knows it
    # The shortest first: a reason at the end ("... so I can compare") is no part of the topic.
    ways = [way for said in reversed(without_reasons(text)) for way in dict.fromkeys((said, casual(said)))]
    return next(filter(None, map(_read, ways)), None)


def _read(text: str) -> PageAbout | None:
    while (cut := _TAIL.sub("", text).rstrip(" .!?,")) != text:
        text = cut
    if (m := _REQUEST.fullmatch(text)) is None:
        m = _ARTICLE.fullmatch(text)
        if m is None or _NO_TOPIC.fullmatch(topic := m["topic"]) or len(topic.split()) > 6 or _HERE.match(topic) or _MORE.search(topic) or _SENTENCE.search(topic):
            return None
        return PageAbout(topic)
    topic, site = m["topic"].strip(" ,"), m["pre"] or m["mid"] or ""
    if found := _FROM.search(topic):
        topic, site = topic[: found.start()], site or found["site"] or found["brand"]
    site = re.sub(r"(?:'s)? (?:web ?site|site)$", "", site, flags=re.I)
    if m["det"].lower() == "the" and not site:
        return None  # "open the page about pricing": a link on the page in front
    if re.fullmatch(_NO_PAGES, site, re.I) or re.fullmatch(rf"{_SITE}|{_NO_PAGES}", topic, re.I):
        return None
    if not re.search(r"\w{2}", topic) or len(topic) > 100 or len(topic.split()) > 14 or _HERE.match(topic) or _MORE.search(topic) or _SENTENCE.search(topic):
        return None
    return PageAbout(topic, site)


# Says where the reader comes from, not which page it is: "example.com/?utm_source=news" is still the front page.
_FOLLOWS = re.compile(r"(?:utm_\w+|t|ref|ref_src|src|source|gclid|gbraid|wbraid|fbclid|msclkid|srsltid|mc_[ce]id|igshid|_g[al]|hl|lang|locale)$", re.I)


def front_page(url: str) -> bool:
    """The first page of a site, in any language: "sony.com/", "sony.com/en-us/"."""
    parts = urlsplit(url)
    return all(_FOLLOWS.match(k) for k, _ in parse_qsl(parts.query, keep_blank_values=True)) and re.fullmatch(r"/?(?:(?:[a-z]{2}(?:[-_][a-z]{2})?|index\.\w+|home)(?:/|$)){0,2}", parts.path, re.I) is not None


def from_site(url: str, site: str) -> bool:
    name = site.lower()
    want = _SITES.get(name) or re.sub(r"\.(?:com|org|net|edu|gov|io)$|[^a-z0-9]", "", name)
    return want in re.sub(r"[^a-z0-9]", "", (urlsplit(url).hostname or "").lower())
