""" "Write a report on the effects of caffeine on sleep", "make me a one-page summary of black holes in Word".

27 December, the owner: each kind of document has its own form. A research paper (research_asks.py), a report of 2 to 4 pages
with sections, a summary of one page (the short answer, key points, sources), an outline and a review. All but the first are
read here, and made from several web pages.

Only an order to make one counts, on a topic that has to be looked up. "Report", "outline" or "critique" is enough by itself.
An everyday word such as summary or review needs a document or a verb of writing: "write a summary of black holes" is a
document, "give me a summary of black holes" and "summarize black holes" stay answers (the owner: what is typed up goes
into Word). "Research black holes and type it up" is a document too. What is there already (this page, the meeting, my
notes), papers, lists of products and a request with a second task are read as before. Essays, letters and the like need
no web pages: brain/writing.py.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .doc_orders import restated
from .product_asks import list_ask, product_ask
from .report_loosely import read as _loosely
from .research_asks import _APP, _FIRST, asks
from .wordings import casual, plain_ask, trimmed, without_ums

MAX_CHARS = 500
MAX_SUBJECT = 160
# Not product_asks' own list: it drops the "like" of "I'd like a report".
_UM = re.compile(r"\b(?:u+h+|u+m+|erm+|er)\b[,.]?\s*|,\s*(?:like|you know)\s*,", re.I)


@dataclass(frozen=True)
class ReportAsk:
    kind: str  # report | summary | outline | review
    subject: str  # "the effects of caffeine on sleep"
    into: str = ""  # Word, Pages, TextEdit, Notes, Google Docs; "" when no app is named


# -------------------------------------------------------------- where it goes
# "In word usage" is no app: what may follow the name of one is limited.
_AFTER_APP = r"(?=\s*(?:[,.;:!?]|$)|\s+(?:about|on|regarding|concerning|covering|explaining|of|for|and|then|with|please|thanks?|that|which)\b)"
_A_DOC = r"(?:a|the)\s+(?:(?:new|blank|separate)\s+)?(?:doc(?:ument)?\b(?:\s+form\b)?)|document\s+form\b"
_PLACE = re.compile(
    rf"[\s,]*\b(?:(?:and\s+)?(?:then\s+)?(?:put|type|write|save|make)\s+(?:it|that|this)\s+(?:up\s+|out\s+)?)?"
    rf"(?:in|into|to|inside(?:\s+of)?|as|using|use|on(?=\s+(?:a\s+)?(?:new\s+)?google\b))\s+(?:(?:{_APP})(?:\s+(?:app|application)\b)?|(?P<doc>{_A_DOC})){_AFTER_APP}",
    re.I,
)
_APP_WORDS = {"word": "Word", "microsoft word": "Word", "pages": "Pages", "textedit": "TextEdit", "text edit": "TextEdit", "google": "Google Docs", "google docs": "Google Docs", "notes": "Notes", "apple notes": "Notes"}
_AN_APP = "|".join(sorted((k.replace(" ", r"\s+") for k in _APP_WORDS), key=len, reverse=True))


def _app(words: str) -> str:
    return _APP_WORDS.get(" ".join(words.lower().split()), "")


def _named(m: re.Match) -> str:
    return next((k.removeprefix("b_").replace("_", " ") for k, v in m.groupdict().items() if v and k != "doc"), "")


# ------------------------------------------------------------------ the order
_VERB = (
    r"(?:(?:write|make|create|generate|prepare|produce|compose|draft|compile|build|type|do|give|whip|put|i\s+need|i\s+want|i'd\s+like|need|want)"
    r"(?:\s+(?:up|out|together))?(?:\s+(?:me|us))?(?:\s+(?:up|out|together))?)"
)
_DET = r"(?:(?:a|an|one|another|some)\s+)?"
# "Make a Word document with a summary of ...", "a new note with a report on ..."
_HOLDER = re.compile(
    rf"(?:(?:a|an)\s+)?(?:(?:new|blank)\s+)?(?:(?P<app>{_AN_APP})\s+)?(?P<what>doc(?:ument)?|note|file)\s+(?:(?:with|of|containing|that\s+(?:has|is|contains))\s+|(?=(?:summari[sz]ing)\b))",
    re.I,
)
# Only these may stand before "report": a weather, credit, bug, book or lab report is something else.
_SIZE = r"(?:\d{1,2}|one|two|three|four|five|a|single)"
_MODIFIER = (
    rf"(?:short|brief|detailed|quick|full|long|little|good|nice|great|solid|proper|professional|formal|thorough|in-depth|comprehensive|extensive|complete|simple|new|concise|well[\s-]written|informative|school|written|whole|really|very"
    rf"|status|comparison|summary|{_SIZE}(?:\s+(?:to|or)\s+{_SIZE})?[\s-]page(?:d)?|multi[\s-]page|half[\s-]page|(?:\d{{1,2}},?\d{{3}}|\d{{3}}|(?:one|two|three|four|five|six|seven|eight|nine|twelve|fifteen|eighteen|twenty[\s-]five)\s+(?:hundred|thousand))[\s-]words?)"
)
# The owner's words for each kind (27 December). These mean a document to make, with no more said:
_TALK = r"(?:of|for)\s+(?:a|an)\s+(?:(?:short|long|\d{1,2}[\s-]minute)\s+)?(?:essay|talk|speech|presentation|lecture|article|book|(?:research\s+)?paper)\s+(?:on|about)\b"
_PLAIN = rf"report|briefing|write[\s-]?up|white[\s-]?paper|case\s+study|(?:one|1)[\s-]?pager|assessment|evaluation|critique|outline|(?:skeleton|structure)(?=\s+{_TALK})"
# These are everyday words, and count only with a document or an app named.
_EVERYDAY = (
    r"summary|summari[sz]ation|overview|synopsis|recap|abstract|digest|run[\s-]?down|brief|(?:cheat|fact)[\s-]?sheet|(?:key|main)\s+points|quick\s+guide|primer"
    r"|account|analysis|review|appraisal|pros\s+and\s+cons(?:\s+list)?|strengths\s+and\s+weaknesses|findings|in[\s-]depth\s+look|deep[\s-]dive|break[\s-]?down|summari[sz]ing(?=\s)"
)
# The kind a word stands for; every other one is a summary.
_KINDS = (
    ("outline", re.compile(r"outline|skeleton|structure", re.I)),
    ("review", re.compile(r"review|assessment|evaluation|critique|appraisal|pros|strengths", re.I)),
    ("report", re.compile(r"report|briefing|write|white|case|account|analysis|findings|in[\s-]depth|deep|break", re.I)),
)
_HEAD = re.compile(
    rf"{_VERB}\s+(?:{_DET}|the\s+(?=(?:key|main)\s+points|pros\b|strengths\b))(?P<before>(?:(?:{_MODIFIER}|(?P<app>{_AN_APP})(?:\s+doc(?:ument)?)?|doc(?:ument)?)[\s,]+)*)"
    rf"(?:(?P<plain>{_PLAIN})|(?P<everyday>{_EVERYDAY}))(?![\w'-])"
    r"(?P<doc>\s+(?:doc(?:ument)?)\b)?",
    re.I,
)
# Between "report" and its topic: how long, for whom, with what.
_PAGES = rf"(?:(?:about|around|roughly|at\s+least)\s+)?(?:{_SIZE}(?:\s+(?:to|or)\s+{_SIZE})?[\s-]pages?(?:\s+(?:long|in\s+length|or\s+so))?)"
_COUNT = r"(?:\d{1,2},\d{3}|\d{1,5}|(?:one|two|three|four|five|six|seven|eight|nine|twelve|fifteen)\s+(?:hundred|thousand)|one|two|three|four|five|six|seven|eight|nine|ten|twenty|a\s+few|a\s+couple\s+of|a\s+hundred|five\s+hundred)"
_LENGTH = rf"(?:(?:in|about|around|roughly|under|at\s+most|at\s+least|no\s+more\s+than)\s+){{0,2}}{_COUNT}[\s-](?:words|sentences?|paragraphs?|lines|bullet(?:\s*points?|s))(?:\s+(?:long|in\s+length|max|or\s+(?:less|so)))?"
_AUDIENCE = r"for\s+(?:(?:my|our|the|a|an)\s+(?:[\w'-]+\s+){0,2}?(?:class|course|homework|assignment|project|presentation|teacher|professor|school|job|work|boss|team|meeting)|school|class|work|homework|me|us)"
_EXTRAS = r"(?:(?:some|a\s+few|a\s+couple\s+of|lots\s+of|many|several|multiple|different|real|good|proper|reliable|web)\s+)*(?:pictures?|photos?|images?|sources|citations|references|websites|web\s+pages|sections|headings)"
_FORM = (
    rf"(?:(?:that\s+is|that's|which\s+is|it\s+should\s+be|make\s+it|keep\s+it|and\s+make\s+it)\s+(?:(?:short|brief|detailed|concise|simple|long|thorough)|{_PAGES}|{_LENGTH}|a\s+page)(?:\s+long)?"
    rf"|(?:with|at|of|and)\s+(?:a\s+(?:total\s+)?(?:length|size|word\s+count)\s+of\s+)?(?:{_PAGES}|{_LENGTH}|{_MODIFIER}(?<=words))(?:\s+(?:in\s+length|in\s+total|total))?"
    rf"|(?:that\s+is\s+|that's\s+|in\s+)?{_PAGES}(?!\s+of\b)|{_LENGTH}(?!\s+of\b)|(?:in\s+)?(?:great(?:er)?\s+|more\s+|full\s+)?(?:detail|depth)"
    rf"|(?:and\s+)?(?:with|including|include|add|cite|use|using|from|based\s+on)\s+{_EXTRAS}(?:\s+(?:and|,)\s*{_EXTRAS})?(?:\s+(?:in|with)\s+it)?"
    rf"|(?:and\s+)?(?:save|type\s+up|write\s+up)\s+(?:it|that)|{_AUDIENCE}|please|thanks?(?:\s+you)?|online|on\s+the\s+(?:web|internet))"
)
_BETWEEN = re.compile(rf"(?:[\s,:]+{_FORM})*", re.I)
_ABOUT = re.compile(
    r"[\s,:]+(?:(?P<by>on|about|of|regarding|concerning|covering|discussing|summari[sz]ing|to|for|at|into)\s+(?:the\s+(?:topic|subject)\s+of\s+)?|(?=(?:comparing|explaining|analy[sz]ing|exploring|describing|how|why)\b))", re.I
)
# Not after "of" or "the": "the meaning of one word" is a topic.
_TAIL = re.compile(rf"(?<!\bof)(?<!\bthe)(?:(?<![,.;!?\s])[\s,.;!?]+|(?<=[,.;!?])\s+){_FORM}[\s.!?]*$", re.I)
# "A black holes report": the topic before the word. None of these words is a topic there.
_NO_TOPIC = (
    r"my|your|our|his|her|their|this|that|these|those|the|it|a|an|of|on|about|for|to|in|with|and|or|from|bug|weather|expense|credit|traffic|police|lab|book|research|news|incident|crash|error|progress|sales|daily|weekly|monthly|annual|quarterly|yearly"
    r"|chapter|lecture|reading|thread|conversation|podcast|transcript|discussion|session|movie|show|book|story|essay|financial|finance|tax|medical|doctor|damage|accident|inspection|audit|performance|class|homework|project|meeting|trip|end|year|month|week|day|morning|bank|test|exam|game|match|episode|q[1-4]|video|page|pages|article|tab|email|e-mail|message"
    r"|file|text|chat|screen|call|audio|word|google|docs?|documents?|textedit|notes?|one|two|three|four|five|report|briefing|summary|overview|case|study|white|paper|literature|review|analysis|card"
)
_TOPIC_FIRST = re.compile(
    rf"{_VERB}\s+(?:a|an|another)\s+(?:(?:{_MODIFIER}|(?P<app>{_AN_APP})(?:\s+doc(?:ument)?)?)[\s,]+)*"
    rf"(?P<topic>(?:(?!(?:{_NO_TOPIC}|{_MODIFIER})(?![\w'-]))[\w'-]+\s+){{1,4}}?)"
    r"(?:(?P<plain>report|briefing|(?:one|1)[\s-]?pager)|(?P<everyday>summary|overview))(?![\w'-])(?P<doc>\s+(?:doc(?:ument)?)\b)?",
    re.I,
)

# ------------------------------------------------------------------ how long
PAGE = 430  # words of a page of a report, with its box, its table and its sources; the last page is not full
_NUMBERS = {"a": 1, "an": 1, "one": 1, "single": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_N = rf"(?:\d{{1,2}}|{'|'.join(_NUMBERS)})"
_IN_PAGES = re.compile(rf"\b(?P<half>half(?:\s+a)?)[\s-]page\b|\b(?:(?P<from>{_N})\s*(?:to|or|-|\u2013)\s*)?(?P<to>{_N})[\s-](?:full\s+)?page[ds]?\b(?!\s+(?:on|about)\b)", re.I)
_IN_COUNTED = re.compile(r"\b(?:(?P<n>\d{1,2}(?:,?\d{3})|\d{2,4})|(?P<said>(?:a|one|two|three|four|five|six|seven|eight|nine|fifteen|twelve)\s+(?:hundred|thousand)))[\s-]words?\b", re.I)
_SHORT_ONE = re.compile(r"\b(?:short|brief|quick|concise|little|small)\b", re.I)
_LONG_ONE = re.compile(r"\b(?:long(?:er)?|lengthy|detailed|in[\s-]depth|comprehensive|extensive|exhaustive|massive|huge|thorough|multi[\s-]page|(?:great(?:er)?|more|full)\s+(?:detail|depth))\b", re.I)


def asked_words(text: str, subject: str = "") -> int:
    """How long the document is to be, in words: "a two-page report", "in 800 words", "a short report". 0 when nothing is said of it.
    What stands in the topic does not count: "a report on short stories"."""
    said = " ".join(text.replace("\u2019", "'").split())
    if subject:
        said = re.sub(re.escape(subject), " ", said, flags=re.I)
    if m := _IN_COUNTED.search(said):
        if m["n"]:
            return int(m["n"].replace(",", ""))
        n, unit = m["said"].lower().split()
        return {**_NUMBERS, "twelve": 12, "fifteen": 15}[n] * (100 if unit == "hundred" else 1000)
    if m := _IN_PAGES.search(said) or subject and _IN_PAGES.search(re.sub(r"\s+(?:on|about)\b", " ", said)):
        if m["half"]:
            return PAGE // 2
        low, high = (int(x) if x.isdigit() else _NUMBERS[x.lower()] for x in (m["from"] or m["to"], m["to"]))
        return max(PAGE // 2, round((low + high) / 2 * PAGE) - 100)
    return PAGE - 30 if _SHORT_ONE.search(said) else 4 * PAGE if _LONG_ONE.search(said) else 0


# ------------------------------------------------------------ writing or asking
# The owner's line: a verb of writing or making means a document; giving, telling and summarizing mean an answer. Not
# "type" alone: that goes where the keyboard is.
_LEADS = (
    r"(?:(?:hey|hi|ok(?:ay)?|so|well|alright|please|now|just|actually|kindly|can|could|would|will|you|i|i'd|we|need|want|like|love|to|go|ahead|and|let's|help\s+me)[\s,]+)*"
)
_WRITING = r"(?:write|writing|make|making|create|creating|generate|prepare|produce|compose|draft|compile|build|type(?=(?:\s+(?:me|us))?\s+(?:up|out)\b)|put(?=(?:\s+(?:me|us))?\s+together\b)|whip(?=(?:\s+(?:me|us))?\s+up\b))"
_WRITE_ORDER = re.compile(rf"^(?:(?:{_APP})[\s,]+(?:and\s+)?)?{_LEADS}{_WRITING}\b(?!\s+down\b)", re.I)
_A_LINE = re.compile(r"\bsentences?\b|\bin\s+(?:a|one)\s+line\b", re.I)  # so short that it is told
# "Write a document about black holes", "type up something about black holes": no word for a kind, so a report.
_A_DOCUMENT = re.compile(
    rf"^{_LEADS}(?:(?:write|make|create|generate|prepare|produce|compose|draft|compile|type\s+up|write\s+up|put\s+together)(?:\s+(?:me|us))?(?:\s+(?:up|out|together))?\s+(?:a|an)\s+(?:(?:blank|{_MODIFIER})\s+)*(?:(?P<app>{_AN_APP})\s+)?(?P<doc>doc(?:ument)?)"
    r"|(?:type|write)\s+(?:up|out)(?:\s+(?:me|us))?\s+(?:something|a\s+page|a\s+few\s+paragraphs|(?:some\s+)?info(?:rmation)?))\s+about\s+(?P<topic>\S.*)$",
    re.I,
)
# "Look up black holes and type it up" ("research ..." is read by research_asks.py)
_FOUND_OUT = re.compile(
    rf"^{_LEADS}(?:look\s+up|look\s+into|read\s+up\s+on|find\s+out\s+about|search\s+(?:up|for)|google)\s+(?P<topic>.+?)(?:[\s,.;]+(?:(?:and|then|also|please)\s+)+|[,.;]\s*)"
    r"(?:type|write)\s+(?:(?:it|that|this|them|everything|all\s+of\s+(?:it|that))\s+(?:all\s+)?up|up\s+(?:what\s+you\s+(?:find|found)|(?:the|your)\s+(?:results|findings)))"
    rf"(?:\s+(?:in|into)\s+(?:a\s+)?(?:new\s+)?(?:(?P<app>{_AN_APP})(?:\s+doc(?:ument)?)?|doc(?:ument)?))?(?:\s+(?:for\s+me|please))?[\s.!?]*$",
    re.I,
)

# ---------------------------------------------------------- what it is not
# A second task. After "and" it needs an object, so "fonts and text" stays a topic.
_TASK = r"(?:send|e-?mail|text|message|share|post|tweet|play|buy|order|call|book|reply|submit|print|upload|remind|tell|add|open|close|read|show|save|put|make|create|write|give|set|turn|find|search|research|go|attach|export|convert|translate)"
_SECOND = re.compile(
    rf"(?:\bthen\s+|[,.;!?]\s*(?:(?:and|then|also|please|now|can\s+you|could\s+you)\s+)*){_TASK}\b"
    rf"|\b(?:and|also)\s+(?:(?:then|also|please|can\s+you|could\s+you)\s+)*{_TASK}\s+(?:it|that|this|them|me|him|her|my|the|a|an|to)\b",
    re.I,
)
_HAD = r"(?:answer|response|reply|results|findings|discussion|conversation|costs|totals|expenses|budget|schedule|receipt|bill|invoice|poem|story|essay|letter|song|passage|reading|report|data|numbers|code|chart|graph|image|photo|picture|game|match|episode|movie|show|class|day|project|page|web\s?page|web\s?site|site|video|article|tab|e-?mail|message|file|document|doc|meeting|chat|screen|conversation|call|pdf|notes?|transcript|selection|paragraph|thread|attachment|recording|lecture|slides|spreadsheet|presentation|podcast|post|text|homework|exam|quiz|test|assignment|worksheet|questions?|reading)s?"
_THERE = re.compile(
    # Pointed at, or their own
    r"^(?:it|this|that|these|those|them|him|her|me|us|you|your|our|the\s+(?:same|above|following|attached)|what(?:ever)?(?:'s|\s+is)?\s+(?:on|in|here|open)|everything\s+(?:on|in|here))\b"
    r"|\b(?:my|mine|i'm|i've|we|we're|here)\b|\bi\s+(?:am|was|have|had|just|read|saw|sent|wrote|got|did)\b"
    r"|\byou\s+(?:just\s+)?(?:said|told|found|wrote|did|gave|saw|read)\b|\b(?:his|her|their)\s+(?:video|e-?mail|message|post|document|notes?|essay|paper|presentation|slides|file)s?\b"
    r"|\b[\w-]+'s\s+(?:e-?mail|message|text|reply|post|document|doc|notes?|file|slides)\b|^(?:lecture|chapter)\b"
    r"|\b(?:this|these)\b(?!\s+(?:year|month|week|decade|century)\b)"
    # "The video", "the last team meeting", "the email from Sam"; not "the video game industry"
    rf"|\b(?:the|that|today's|yesterday's)\s+(?:(?:current|open|last|latest|whole|entire|team|staff|morning)\s+){{0,3}}{_HAD}(?=\s*(?:$|[,.;!?])|\s+(?:i|we|that|which|from|with|in|on|about|yesterday|today|so\s+far|above|below)\b)"
    r"|\b(?:last\s+night|tonight)'s\b|\b(?:on|in)\s+(?:the|this|my)\s+screen\b|^(?:chapter|page|section|paragraph|unit|lesson)\s+\d|^(?:a|an|the)\s+(?:bug|issue|crash|error)\b"
    r"|^(?:today|yesterday|the\s+day|what\s+happened)$|^(?:the\s+)?(?:(?:key|main|most\s+important|important|central|basic)\s+)?(?:ideas?|points|arguments|takeaways|content|contents|text|topic|subject)$",
    re.I,
)


# Why it is wanted: "... because I need it for work". Not "the world as we know it".
_REASON = re.compile(r"[\s,]+(?:(?:be)?cause|since|as|so(?:\s+that)?)\s+(?:i|we|my)\b(?!\s+know\b).*$", re.I)


def _subject(rest: str) -> str:
    """The topic in its own words; "" when there is none to look up."""
    if len(rest) > MAX_SUBJECT + 100:
        return ""
    said = rest.strip(" ,:;.!?")
    if not _SECOND.search(said):
        said = _REASON.sub("", said)
    while (cut := _TAIL.sub("", said).strip(" ,:;.!?")) != said:
        said = cut
    if len(said) < 2 or len(said) > MAX_SUBJECT or len(said.split()) > 25 or _SECOND.search(said) or _THERE.search(said.replace("as we know it", "")):
        return ""
    return said


# What may lead from the word to its topic, where it is not "on", "about" or "of".
_ALSO_BY = {"quick guide": ("to",), "primer": ("to",), "cheat sheet": ("for",), "in depth look": ("at", "into"), "deep dive": ("into",)}
# A review of one of these, or one to leave on these sites, is their own opinion.
_SITE = r"(?:amazon|yelp|google|trip\s?advisor|(?:the\s+)?(?:app|play)\s+store)"
_THEIR_REVIEW = re.compile(rf"^(?:the\s+(?:(?:new|local)\s+)?(?:[\w'-]+\s+)?(?:restaurant|hotel|cafe|app|product|place|shop|store|seller|driver|service|food|order)|{_SITE})$|^{_SITE}\s+(?:saying|that|about|for)\b|\b(?:on|for)\s+{_SITE}$|\bperformance\b", re.I)
# The line round a thing, or a drawing of one.
_DRAWN = re.compile(r"^(?:(?:a|an)\s+[\w-]+|(?:the\s+)?(?:text|cells?|shape|border|letters?|words?|object|logo|square|circle|box|table))$", re.I)


def _by_fits(noun: str, by: str | None) -> bool:
    """Whether "on", "of", "to" ... may stand between this word and its topic."""
    if by is None:
        return True
    if noun == "account":  # "create an account on Netflix"
        return by in ("of", "about")
    return by not in ("to", "for", "at", "into") or by in _ALSO_BY.get(noun, ())


def _read(said: str, into: str, writes: bool) -> ReportAsk | None:
    document = bool(into)
    if m := _FIRST.match(said):
        into, document, said = _named(m), True, said[m.end() :]
    said = trimmed(said)
    places = list(_PLACE.finditer(said))
    if places:
        document = True
        into = next((n for p in reversed(places) if (n := _named(p))), into)
        said = _PLACE.sub("", said)
    # "Make a doc with a summary of ...": the order without what is to hold it.
    if (order := re.match(rf"{_VERB}\s+", said, re.I)) and (holder := _HOLDER.match(said, order.end())):
        document = True
        into = into or _app(holder["app"] or "") or ("Notes" if holder["what"].lower() == "note" else "")
        said = said[: order.end()] + said[holder.end() :]
    if head := _HEAD.match(said):
        if found := _topic_after(said, head, into, document, writes):
            return found
    return _topic_before(said, into, document, writes) or (_no_kind_said(said, into) if writes else None)


def _noun(head: re.Match) -> str:
    return " ".join((head["plain"] or head["everyday"]).lower().replace("-", " ").split())


def _made(head: re.Match, said: str, into: str, document: bool, writes: bool) -> tuple[str, str] | None:
    """The kind and the app; None when the word needs a document or a verb of writing and has neither."""
    if head["app"]:
        into, document = into or _app(head["app"]), True
    document = document or bool(head["doc"]) or re.search(r"\bdoc", said[: head.end()], re.I) is not None
    if head["everyday"] and not document and (not writes or _A_LINE.search(said) or re.match(r"(?:an?\s+)?google\b", head.groupdict().get("before") or "", re.I)):
        return None
    word = head["plain"] or head["everyday"]
    return next((kind for kind, rx in _KINDS if rx.match(word)), "summary"), into


def _topic_after(said: str, head: re.Match, into: str, document: bool, writes: bool) -> ReportAsk | None:
    """ "A report on black holes"."""
    if not (made := _made(head, said, into, document, writes)):
        return None
    noun, about = _noun(head), None
    if noun.startswith("summari") and noun.endswith("ing"):  # "a document summarizing ..."
        about = re.compile(r"summari[sz]ing\s+", re.I).match(said, head.start("everyday"))
    elif not (made[0] == "outline" and (about := re.compile(rf"\s+{_TALK}\s+", re.I).match(said, head.end()))):
        about = _ABOUT.match(said, _BETWEEN.match(said, head.end()).end())
        if about and "by" in about.re.groupindex and not _by_fits(noun.replace("cheatsheet", "cheat sheet"), (about["by"] or "").lower() or None):
            about = None
    if not about:
        return None
    subject = _subject(said[about.end() :])
    if not subject or made[0] == "review" and _THEIR_REVIEW.search(subject) or made[0] == "outline" and _DRAWN.match(subject):
        return None
    return ReportAsk(made[0], subject, made[1])


def _topic_before(said: str, into: str, document: bool, writes: bool) -> ReportAsk | None:
    """ "A black holes report": nothing but its form may follow."""
    if not (head := _TOPIC_FIRST.match(said)) or _BETWEEN.match(said, head.end()).end() != len(said.rstrip(" .!?")):
        return None
    made, subject = _made(head, said, into, document, writes), _subject(head["topic"])
    return ReportAsk(made[0], subject, made[1]) if made and subject else None


def _no_kind_said(said: str, into: str) -> ReportAsk | None:
    """ "A Word document about black holes"."""
    if not (m := _A_DOCUMENT.match(said)) or not (subject := _subject(m["topic"])):
        return None
    return ReportAsk("report", subject, into or _app(m["app"] or ""))


# "Write five pages about coral reefs", "a four page document on ...", "800 words on the Panama Canal": how much and on what, and no
# word for a kind that is known. "Make a page about ..." may be a web page, and an essay is the user's own (writing.py).
_WORD_COUNT = r"(?:\d{1,2},?\d{3}|\d{2,3}|(?:a|one|two|three|four|five|six|seven|eight|nine|twelve|fifteen)\s+(?:hundred|thousand))[\s-]words?"
_SOME_PAGES = re.compile(
    rf"^{_LEADS}(?:(?:(?:write|draft|compose|produce|generate|prepare|craft|develop|provide|construct|assemble|design|do|make|create|give|get|have|need|want|type(?:\s+(?:up|out))|put\s+together|work\s+up)(?:\s+(?:me|us|up|out|together))*)\s+)?"
    rf"(?:about\s+|around\s+|roughly\s+|like\s+|maybe\s+)?(?:(?:a|an)\s+(?:(?:full|whole|single|good|nice|quick|short|detailed)\s+)?)?(?P<size>(?:{_N}[\s-]pages?|{_WORD_COUNT})(?:[\s-]long)?)(?:\s+(?:written|typed))?"
    rf"(?:\s+(?:of|worth\s+of)\s+(?:text|writing|content|information|info))?(?:\s+(?:(?:{_MODIFIER})\s+)*(?:report|doc(?:ument)?|text|piece|thing|study|write[\s-]?up))?"
    r"(?:\s+(?:about|on|regarding|covering|concerning|describing|detailing|explaining)\s+(?:the\s+(?:topic|subject)\s+of\s+)?|\s+(?:study|summary|overview|account|analysis|description|rundown|discussion)\s+(?:of|on)\s+|\s+(?=(?:brief\s+|short\s+)?history\s+of\s))(?P<topic>\S.*)$", re.I)  # fmt: skip
_A_PAGE_WRITTEN = re.compile(rf"^{_LEADS}(?:write|draft|compose|produce|generate|prepare|type\s+(?:up|out)|write\s+up)\b", re.I)


def _pages_on(said: str) -> ReportAsk | None:
    m = _SOME_PAGES.match(said)
    if m and re.match(r"(?:a\s+)?page", m["size"], re.I) and not _A_PAGE_WRITTEN.match(said):
        return None
    subject = _subject(m["topic"]) if m else ""
    return ReportAsk("report", subject, "") if subject else None


def _in_any_words(text: str) -> ReportAsk | None:
    """ "Heat pump report, one page please." """
    if not (found := _loosely(text)) or not (subject := _subject(found[1])):
        return None
    before = re.compile(rf"(?:{_NO_TOPIC})(?![\w'-])", re.I)
    if re.search(rf"{re.escape(found[1])}\s+{re.escape(found[0])}", text, re.I) and any(before.fullmatch(w) for w in subject.split()):
        return None  # "a one page weather report"
    return ReportAsk(next((kind for kind, rx in _KINDS if rx.match(found[0])), "summary" if re.match("summ|over", found[0], re.I) else "report"), subject)


def _typed_up(text: str, said: str) -> ReportAsk | None:
    """ "Research black holes and type it up"."""
    if re.search(r"research", text, re.I) and (found := asks(text)) and found.written:
        subject = _subject(found.subject)
        return ReportAsk(found.written, subject, found.into) if subject and not found.here else None
    if (m := _FOUND_OUT.match(said)) and (subject := _subject(m["topic"])):
        return ReportAsk("report", subject, _app(m["app"] or ""))
    return None


def _either(said: str, plain: str, writes: bool) -> ReportAsk | None:
    """The order as it was said, or in doc_orders' plain form."""
    found, other = _read(said, "", writes), _read(plain, "", writes) if plain else None
    if not found or other and other.kind == found.kind and found.subject.lower().startswith(f"{other.subject.lower()} "):
        return other or found  # its topic is without "because I need it for work"
    return found


def report_ask(text: str) -> ReportAsk | None:
    """Which report or summary is to be made, and on what; None when none is asked for."""
    if len(text) > MAX_CHARS:
        return None
    # Runs of punctuation would make the searches below slow.
    said = re.sub(r"([,.;:!?])(?:\s*[,.;:!?])+", r"\1", " ".join(text.replace("\u2019", "'").split()))
    if re.search(r"research|\b(?:type|write)\b.*\bup\b", said, re.I) and (found := _typed_up(said, trimmed(plain_ask(without_ums(said))))):
        return found
    if not re.search(r"\bdoc|\b(?:type|write)\s+(?:up|out|me\s+up)\b|report|briefing|write[\s-]?up|summar|overview|pager|synopsis|recap|abstract|digest|run[\s-]?down|brief|outline|sheet|points|guide|primer|paper|case|account|analysis|review|assessment|finding|evaluation|critique|apprais|pros|strengths|skeleton|structure|look|dive|break|\b(?:pages?|words?)\b", text, re.I):
        return None
    said = " ".join(_UM.sub("", without_ums(said)).split())
    said = trimmed(plain_ask(casual(said)))
    said = re.sub(r"\b(of|on|about|you)\s+like\s+(?=(?:the|a|an|write|make)\s)", r"\1 ", said, flags=re.I)
    plain = restated(text)
    # A verb of writing counts only where nothing else is found, and as it was said: restated() says "write" for "give me" too.
    if not (found := _either(said, plain, False)) and _WRITE_ORDER.match(said):
        found = _either(said, plain, True)
    if not found:
        found = _pages_on(said) or _in_any_words(text)
    if not found:
        return None
    # Papers and lists of products have their own forms.
    if (other := asks(text)) and other.kind == "paper" or product_ask(text) or list_ask(text):
        return None
    return found
