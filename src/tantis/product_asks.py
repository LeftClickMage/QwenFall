""" "Write me a summary of the ProMaster series of citizen watches, and I want a photo of each with its name and price. In Word."

27 December: no rule read that, and the small model made up watches. Such a request is for a list of real products, to be
looked up on the web and put into a document with a photo, name and price of each. The words decide it, so code reads them.

Only several things that are bought count, with their photos (or name and price), for a document or with a photo of each. A
price of one thing, pictures to look at, research, a spreadsheet, a website, the files on the Mac, buying and sending are
read as before.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .doc_orders import list_restated
from .research_asks import _APP
from .wordings import casual, plain_ask, trimmed, without_ums

MAX_CHARS = 500


@dataclass(frozen=True)
class ProductAsk:
    subject: str  # "the ProMaster series of citizen watches"
    into: str = ""  # Word, Pages, TextEdit, Notes, Google Docs; "" when none is named
    summary: bool = False  # a summary of them is wanted too
    most: int = 0  # "the top 10"; 0: all
    under: float = 0  # "under $500"; 0: no limit
    photo: bool = field(default=False, compare=False)  # photos were asked for
    price: bool = field(default=False, compare=False)  # prices were
    also: tuple[str, ...] = field(default=(), compare=False)  # what else of each: "state", "release date"


# ------------------------------------------------------------ what is wanted
_PHOTO = re.compile(r"\b(?:photos?|photographs?|pictures?|pics?|images?)\b", re.I)
_PRICE = re.compile(r"\b(?:prices?|priced|pricing|costs?|how much|msrp)\b", re.I)
_NAME = re.compile(r"\bnames?\b", re.I)
_SPECS = re.compile(r"\b(?:specs?|specifications?)\b", re.I)
_SUMMARY = re.compile(r"\b(?:summary|summari[sz]e|summari[sz]ing|overview|descriptions?|describ(?:e|ing)|rundown|(?:a|short|quick)\s+write[\s-]?up)\b", re.I)
_ORDER = re.compile(r"\b(?:write|make|create|put|find|give|get|show|list|compile|build|generate|type|do|look|gather|collect|want|need|like|see|prepare|draw|document|doc|table|summary|catalog(?:ue)?|overview)\b", re.I)
_DOCUMENT = re.compile(r"\b(?:docs?|documents?)\b", re.I)
_INTO = re.compile(rf"\b(?:in|into|to|onto|on|inside(?:\s+of)?|as|using|use|make|create|start|open|write|type)\s+(?:(?:me|it|them|this|that)\s+(?:(?:in|into)\s+)?)?(?:{_APP})\b(?!\s+(?:of|from|about)\b)", re.I)
_APP_DOC = re.compile(r"\b(?:(?P<w>word)|(?P<p>pages)|(?P<t>text\s?edit)|(?P<g>google))\s+(?:docs?|documents?|file)\b", re.I)


def _into(said: str) -> str:
    if places := list(_INTO.finditer(said)):
        return next(k.replace("_", " ") for k, v in places[-1].groupdict().items() if v)
    if m := _APP_DOC.search(said):
        return {"w": "Word", "p": "Pages", "t": "TextEdit", "g": "Google Docs"}[m.lastgroup]
    return ""


# ---------------------------------------------------------- what it is not
_NOT = re.compile(
    r"\bhow\s+(?:do|can|would|should|to)\b|^(?:what(?!\s+i\s+(?:want|need))|why|where|how|is|are|does|can\s+i|do\s+i)\b"
    r"|\b(?:spread\s?sheets?|excel|csv|google\s+sheets?|numbers\s+app|slides?(?:how)?|power\s?point|keynote|presentation)\b"
    r"|\b(?:send|e-?mail|share|tweet|upload|print)\b|\b(?:text|message)\s+(?:it|this|that|them|me|my|him|her)\b"
    r"|(?:^|\b(?:and|then|please|to|you)\s+)(?:buy|order|purchase)\b|\b(?:cart|basket|check\s?out|wish\s?list)\b"
    r"|\b(?:story|stories|essay|letter|poem|resume|speech|research(?:ing)?)\b|\byou\s?tube\b|\bvideos?\b(?!\s+(?:game|camera|card|doorbell|projector|console))|\b(?:open|close|quit|hide|launch)\s+(?:the\s+)?photos\b"
    r"|\b(?:web\s?site|web\s?page)\s+(?:about|on|for)\b"
    r"|\b(?:this|that|the\s+current)\s+(?:web\s?)?(?:page|article|website|site|tab|document|file|photo|picture|list|table|email)\b"
    r"|^(?:summari[sz]e|put|copy|paste|save|move|add)\s+(?:this|that|it|these|those)\b"
    # Work on a document or files that are there already
    r"|^(?:resize|rename|delete|remove|read|scroll|compare|crop|move|align|select|download|make\s+(?:the|all\s+the)\s+\w+\s+(?:smaller|bigger|larger))\b|\b(?:in|from)\s+the\s+doc(?:ument)?\b"
    # Their own things, on the Mac
    r"|\b(?:of|in|on|from)\s+my\b|\bmy\s+(?:own\s+)?(?:photos?|pictures?|images?|files?|documents?|folders?|screenshots?|downloads?|desktop)\b"
    r"|\b(?:folder|finder|camera\s+roll|screenshots?|photos\s+app)\b|\bon\s+the\s+(?:desktop|mac|computer|screen)\b|\bin\s+downloads\b",
    re.I,
)
# Without a price, photos of these are not of products. Only the head counts: "dog beds" are sold.
_UNSOLD = re.compile(
    r"(?:countr(?:y|ies)|capitals?|states|cities|presidents?|people|persons?|players|actors|actresses|singers|artists|authors|animals|birds|dogs|cats|pupp(?:y|ies)|kittens|breeds|fish|flowers|plants|trees|planets|flags|mountains|rivers|lakes|dinosaurs|insects|landmarks|monuments|paintings|teachers|students|employees|members|scientists|kings|queens|senators|teams|family|friends|recipes|steps|exercises)$",
    re.I,
)

# -------------------------------------------------------------- the subject
_N = {w: i for i, w in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)} | {"fifteen": 15, "twenty": 20, "thirty": 30, "fifty": 50}
_NUM = rf"(?:\d{{1,3}}|{'|'.join(_N)})"
_MOST = re.compile(rf"\b(?:top|best|first)\s+(?P<a>{_NUM})\b|\b(?<!every )(?<!each )(?P<b>{_NUM})\s+(?=(?:of\s+(?:the|their)|best|cheapest|newest|latest|most)\b)", re.I)
_UNDER = re.compile(
    r"[\s,]*(?:\b(?:that\s+(?:are|cost)\s+|which\s+(?:are|cost)\s+|priced\s+|costing\s+)?(?:under|below|less\s+than|cheaper\s+than|no\s+more\s+than|up\s+to)\s+\$?\s?(?P<a>\d[\d,]{0,8}(?:\.\d\d)?)(?P<ak>k\b)?(?!\s*(?:mm|cm|inch|in\b|\"|pounds|lbs|oz|grams|years|\d))(?:\s*(?:dollars|bucks))?"
    r"|\$\s?(?P<b>\d[\d,]{0,8}(?:\.\d\d)?)(?P<bk>k\b)?\s+(?:or\s+(?:less|under|below)|and\s+(?:under|below)))",
    re.I,
)

_UM = re.compile(r"\b(?:u+h+|u+m+|erm+|er)\b[,.]?\s*|,\s*(?:like|you know)\s*,|\blike\s+(?=(?:a|an|all|every|each|with)\b)", re.I)
# Punctuation that was misheard inside a sentence: "the ProMaster. series of citizen watches"
_BROKEN = re.compile(r"[.?!,]\s+(?=(?:series|line-?up|collection|of|watches)\b)", re.I)
_CUT_APART = re.compile(r"(?:[.?!;:]+|,(?!\d))\s+|\s+(?:and|then|also|but)\s+(?=(?:i\b|i'd\b|include\b|put\b|make\b|give\b|add\b|then\b|also\b|write\b|find\b|get\b|show\b|list\b|type\b|save\b|can\b|could\b))", re.I)
_PLACE = re.compile(
    rf"[\s,]*\b(?:(?:and\s+)?(?:put|type|write|save)\s+(?:it|them|that|this|all\s+of\s+(?:it|that))\s+)?(?:in|into|to|onto|on|inside(?:\s+of)?|as|using|use)\s+(?:(?:{_APP})|(?:a|the)\s+(?:new\s+)?(?:doc|document)\b)(?:\s+(?:app|application)\b)?",
    re.I,
)
_WORDS_OF_IT = r"(?:photos?|photographs?|pictures?|pics?|images?|names?|prices?|pricing|costs?|specs?|specifications?|descriptions?|summary|how\s+much)"
# What else is wanted of each thing, as `also` names it. "When each came out" is its release date.
_ATTRIBUTES = (
    ("release date", r"release\s+(?:dates?|years?)|when\s+(?:each(?:\s+one)?|they|it)\s+(?:came\s+out|(?:was|were)\s+released)"),
    ("model number", r"model\s+numbers?"), ("battery life", r"battery\s+life"), ("screen size", r"screen\s+sizes?"), ("storage", r"storage"),
    ("state", r"states?"), ("location", r"locations?"), ("address", r"address(?:es)?"), ("capital", r"capitals?"), ("population", r"populations?"),
    ("area", r"area"), ("height", r"heights?"), ("length", r"lengths?"), ("elevation", r"elevations?"), ("year", r"years?"), ("size", r"sizes?"),
    ("weight", r"weights?"), ("color", r"colou?rs?"), ("material", r"materials?"), ("resolution", r"resolution"), ("manufacturer", r"manufacturers?"),
    ("brand", r"brands?"), ("rating", r"ratings?"), ("link", r"links?"), ("specs", r"specs?|specifications?"),
)
_ATTRIBUTE = re.compile("|".join(rf"\b(?P<a{i}>{rx})\b" for i, (_, rx) in enumerate(_ATTRIBUTES)), re.I)
_ANY_ATTRIBUTE = "|".join(rx for _, rx in _ATTRIBUTES)
_OF_EACH = r"(?:a|an|the|their|its|each|also|some|big|small|good|clear|full|official|current)"
# Where the subject ends: what is wanted of each, where it is from, who it is for.
_END = re.compile(
    rf"(?:^|[\s,]+)(?:(?:along\s+with|together\s+with|including|includes?|showing|complete\s+with|as\s+well\s+as)\b"
    rf"|plus\s+(?=(?:{_OF_EACH}\s+)*(?:{_WORDS_OF_IT}|{_ANY_ATTRIBUTE})\b)"  # not "Apple TV plus shows"
    # "With" only before what is wanted: "supported with the new software update" is part of the subject.
    rf"|with\s+(?=(?:{_OF_EACH}\s+)*(?:{_WORDS_OF_IT}|{_ANY_ATTRIBUTE})\b|(?:their|how\s+much)\b)"
    rf"|and\s+(?=(?:{_OF_EACH}\s+)*{_WORDS_OF_IT}\b|(?:{_OF_EACH}\s+)+(?:{_ANY_ATTRIBUTE})\b|(?:how\s+much|what\s+each|when\s+(?:each|they|it))\b)"
    r"|in\s+(?:chronological\s+)?order\b"
    r"|(?:that|which)\s+(?:has|have|includes?|shows?|lists?)\b|(?:from|on|off)\s+(?:the|their|its)\s+(?:(?:official|own|company(?:'s)?)\s+)*(?:web\s?site|site|store|page)\b|from\s+[\w-]+\.com\b|online\b|(?:on|from|off|across)\s+the\s+(?:web|internet)\b"
    r"|(?:that\s+)?(?:they|it|the\s+company|the\s+brand)\s+(?:currently\s+)?(?:sells?|makes?|has|have|offers?)\b|(?:sorted|ordered|organi[sz]ed)\s+by\b"
    r"|for\s+(?:me|us|my|our)\b|please\b|thanks?\b|thank\s+you\b|so\s+(?:that\s+)?(?:i|we)\b|because\b|if\s+you\b|(?:in|into)\s+(?:a\s+)?(?:table|list)\b).*$",
    re.I,
)
_LEAD = re.compile(
    r"(?:(?:hey|ok(?:ay)?|so|oh|yo|now|also|and|then|please|just|actually|tantis|can|could|would|will|you|i|i'd|we|want|need|like|love|to|let's|go|ahead|open|launch|start|pull"
    r"|write|writing|make|create|put|together|fetch|grab|retrieve|extract|locate|identify|search|find|finding|give|get|show|list(?:ing)?|compile|build|generate|type|do|look|up|out|gather|collect|prepare|draw|research|have|see|research"
    r"|me|us|a|an|some|new|blank|word|pages|google|microsoft|short|quick|brief|detailed|nice|good|small|little|full|complete|whole|simple|organi[sz]ed|neat|proper"
    r"|summary|summari[sz](?:e|ing)|overview|description|rundown|write[\s-]?up|document|doc|file|table|catalog(?:ue)?|guide|report|page|sheet|information|info"
    r"|of|about|on|for|with|it's|it is|listing|showing|containing|featuring|detailing|describing|that|which|has|lists|shows"
    rf"|what i (?:want|need) is|see|the(?=\s+{_WORDS_OF_IT}\b)|{_WORDS_OF_IT}(?!\s+(?:printers?|frames?|albums?|books?)\b)|their|its)(?![\w'-])[\s,]*)*",
    re.I,
)
_ALL = re.compile(rf"(?:(?P<each>(?:each|every)(?:\s+(?:single|one))*(?:\s+of)?)|all(?:\s+of)?|(?:top|best|first)\s+{_NUM}|{_NUM}(?:\s+of)?(?=\s)|different|various|several)(?![\w'-])(?:\s+(?:the|their|its|of|different)(?![\w'-]))*\s*", re.I)
_BEST_N = re.compile(rf"^the\s+(?=(?:{_NUM}\s+)?(?:best|cheapest|newest|latest)\b|(?:top|{_NUM})\s)|^(?:top|best|first)\s+{_NUM}\s+|^{_NUM}\s+(?=(?:best|cheapest|newest|latest|most)\b)", re.I)
# Words that only point at what is named elsewhere: "a photo of each one".
_POINTS = re.compile(r"(?:(?:the|a|an|single|one|ones|them|these|those|it|its|their|theirs|products?|items?|models?|things?|versions?|all|each|every|of|and|too|also|well|in|there|sells?|they|have)(?![\w'-])\s*)*", re.I)


def _subject(said: str) -> str:
    """The first words that name the things; "each watch" only when nothing else does."""
    weak = ""
    for clause in _CUT_APART.split(said):
        words = _PLACE.sub("", clause).strip(" .,;:!?")
        each = False
        for _ in range(4):  # "a list of all the ...", "photos of each of the ..."
            before = words
            words = words[_LEAD.match(words).end() :]
            words = _END.sub("", words).strip(" .,;:!?")  # after the lead: "a doc with each Tudor watch"
            words = _BEST_N.sub("", words)
            if m := _ALL.match(words):
                each, words = each or bool(m["each"]), words[m.end() :]
            if words == before:
                break
        words = re.sub(r"[\s,]+(?:too|as\s+well|also|and|in|on|all|there\s+(?:is|are))$", "", words.strip(" .,;:!?"), flags=re.I)
        if len(words) < 2 or _POINTS.fullmatch(words):
            continue
        if not (each and len(words.split()) == 1):
            return words
        weak = weak or words
    return weak


def _prepared(text: str) -> str:
    """The request without ums, "can you", "for me" and the like."""
    # A run of commas would make the searches below slow.
    said = re.sub(r"(?:\s*,){2,}", ",", " ".join(text.replace("\u2019", "'").split()))
    said = " ".join(_UM.sub("", without_ums(said)).split())
    return trimmed(plain_ask(casual(said)))


def _limit(said: str) -> tuple[str, float]:
    """The request without "under $500", and the limit."""
    if not (m := _UNDER.search(said)):
        return said, 0.0
    number, k = (m["a"], m["ak"]) if m["a"] else (m["b"], m["bk"])
    return " ".join((said[: m.start()] + said[m.end() :]).split()), float(number.replace(",", "")) * (1000 if k else 1)


def _made(subject: str, said: str, most: int, under: float) -> ProductAsk:
    """With what is wanted of each, read from the words around the subject: "photo printers" asks for no photo."""
    rest = _BROKEN.sub(" ", said).replace(subject, " . ")
    also = dict.fromkeys(_ATTRIBUTES[int(m.lastgroup[1:])][0] for m in _ATTRIBUTE.finditer(rest))
    return ProductAsk(subject, _into(said), bool(_SUMMARY.search(rest)), most, under, bool(_PHOTO.search(rest)), bool(_PRICE.search(rest)), tuple(also))


def product_ask(text: str) -> ProductAsk | None:
    """What products a document with their photos and prices is wanted of; None when that is not asked."""
    if len(text) > MAX_CHARS or not (_PHOTO.search(text) or _PRICE.search(text)):
        return None
    said = _prepared(text)
    photo, price = bool(_PHOTO.search(said)), bool(_PRICE.search(said))
    if not (photo or price and _NAME.search(said)) or not (_ORDER.search(said) or _INTO.search(said)) or _NOT.search(said):
        return None
    into = _into(said)
    if not (into or _DOCUMENT.search(said) or photo and (price or _NAME.search(said) or _SPECS.search(said))):
        return None
    said, under = _limit(said)
    most = 0
    if m := _MOST.search(said) or re.search(rf"\b(?:of|list|find|show(?:\s+me)?|give\s+me|get(?:\s+me)?)\s+(?P<a>{_NUM})\s+(?=\w)(?P<b>)", said, re.I):
        number = (m["a"] or m["b"]).lower()
        most = _N.get(number) or int(number)
    subject = _subject(_BROKEN.sub(" ", said))
    if not subject or len(subject) > 120 or len(subject.split()) > 16:
        return None
    head = re.split(r"\s+(?:of|in|from|at|that|who)\s+", subject)[0]
    if not price and (_UNSOLD.search(head) or re.match(r"(?:my|our)\b", subject, re.I)):
        return None
    # Several of them: "the price of the Diver" with its photo is one thing.
    several = most > 1 or re.search(r"\b(?:all|each|every|series|line-?up|line|collection|range|models|brand|them|their)\b", said, re.I)
    if not (several or any(re.search(r"[a-rt-z]s$", w, re.I) for w in subject.split() if w.lower() not in ("its", "is", "this"))):
        return None
    return _made(subject, said, most, under)


# ------------------------------------------------- a complete list of things
# "Find all Netflix approved cameras": no document and no photo need be named. So that nothing else is taken for one, the
# request has to start as such a request does: an order or a question, then "all", "every" or "a complete list of".
_EVERY = re.compile(r"\b(?:all|every|each|complete|full|entire|whole)\b", re.I)
_A_LIST = r"(?:(?:a|an|the)\s+)?(?:(?:complete|full|entire|whole|new|word|google)\s+)*(?:list|table|document|doc|catalog(?:ue)?|line-?up)\s+(?:(?:of|with|listing|showing|containing)\s+)?"
_QUANT = r"(?:(?:all|every(?:\s+single)?|each(?:\s+and\s+every)?)(?:\s+(?:one\s+)?of)?|(?:(?:a|the)\s+)?(?:complete|full|entire|whole)\s+(?:list|line-?up)\s+of(?:\s+(?:all|every))?(?:\s+of)?)(?![\w'-])(?:\s+(?:the|of)(?![\w'-]))*\s*"
# "Make", "put" and the like change things, unless it is a list that is to be made.
_SEEK = r"(?:find(?:\s+out)?|list(?:\s+out)?|show|get|give|tell|compile|gather|collect|look\s+up|search(?:\s+up|\s+for|\s+the\s+web\s+for)?|pull\s+up|i\s+(?:want|need)(?:\s+to\s+(?:see|know|find))?|i'd\s+like(?:\s+to\s+(?:see|know))?|see)"
_BUILD = r"(?:make|create|write|put\s+together|build|type(?:\s+up)?|generate|draw\s+up|prepare|i\s+(?:want|need)|i'd\s+like)"
_ASKS = re.compile(
    rf"(?:(?:hey|ok(?:ay)?|so|now|and|also|please|yo|actually|tantis)[\s,]+)*(?:(?:go\s+(?:and\s+|online\s+and\s+)?|let'?s\s+|open\s+(?:up\s+)?(?:word|pages|google\s+docs|safari)\s+(?:and|then)\s+))?"
    rf"(?:(?:{_SEEK}(?:\s+(?:me|us))?(?:\s+(?:online|on\s+the\s+web))?\s+(?:{_A_LIST})?|{_BUILD}(?:\s+(?:me|us))?\s+{_A_LIST}"
    rf"|(?:what|which)(?:\s+(?:are|were|is)|'re)\s+(?=(?:all|every|(?:a|the)\s+(?:complete|full))\b)|(?=(?:a\s+)?(?:complete|full)\s+list\b|list\s+of\s+all\b)(?:{_A_LIST})?){_QUANT}"
    rf"|(?:what|which)\s+(?=[^.?!]{{3,80}}?\s+are\s+all\b))",
    re.I,
)
# Another thing to be done with them.
_ACTS = re.compile(
    r"\b(?:and|then)\s+(?:then\s+)?(?:delete|close|quit|open\s+(?:them|it|all|each)|move|rename|remove|select|replace|send|play|buy|order|click|download|install|uninstall|cancel|archive|mute|hide|fix|change|turn|make\s+(?:them|it))\b"
    r"|\b(?:send|e-?mail|share|tweet|upload|print|research(?:ing)?)\b|\b(?:spread\s?sheets?|excel|csv|google\s+sheets?|slides?(?:how)?|power\s?point|keynote|presentation)\b"
    r"|\b(?:cart|basket|check\s?out|wish\s?list|you\s?tube)\b|\bvideos?\b(?!\s+(?:game|camera|card|doorbell|projector|console))"
    r"|\b(?:text|message)\s+(?:it|this|that|them|me|him|her)\b",
    re.I,
)
# On the screen, on the Mac, their own, or what was spoken of: not to be looked up on the web.
_NEAR = re.compile(
    r"\b(?:my|mine|our|i|i've|i'm|we|we've|your|yourself)\b|\byou\b(?!\s+can\s+buy\b)|\b(?:this|these|those)\b(?!\s+(?:year|month)\b)|\bthat\s+(?:page|site|website|video|document|file|list|folder|email|article)\b|\bhere\b"
    r"|\b(?:on|in|from|off)\s+(?:the|that)\s+(?:current\s+)?(?:screen|page|site|website|web\s?page|video|document|doc|folder|file|list|article|e?mail|chat|table|text|spreadsheet|picture|photo|window|sidebar|menu(?:\s+bar)?|tool\s?bar|dock|desktop|mac|computer|laptop|left|right|drive|downloads|transcript)\b"
    r"|\bin\s+(?:finder|downloads|documents|mail|notes|messages|safari|chrome|zen|word|pages)\b|\b(?:camera\s+roll|open\s+right\s+now|currently\s+(?:open|running)|running\s+right\s+now)\b"
    r"|\b(?:x\s*[=^+]|y\s*=)|[=^]"
    # Said in the video or the text that is open
    r"|\b(?:he|she)\b|\b(?:mention(?:s|ed)?|talk(?:s|ed|ing)?\s+about|recommend(?:s|ed)|compares|shown)\b|\b(?:they|he|she)\s+(?:mention|talk|recommend|compare|use|show|say|said)\w*|\bwhat\s+(?:it|they)\s+(?:does|do)\b",
    re.I,
)
# Things of a computer, a page, a sum or a program. Looked for as what is listed ("all the PDF files"), not inside a name.
_NOT_THINGS = re.compile(
    r"\b(?:files?|folders?|photos?|pictures?|images?|screenshots?|e-?mails?|mail|messages?|texts?|tabs?|windows?|apps?|applications?|programs?|notes?|bookmarks?|contacts?|events?|reminders?|alarms?|timers?|meetings?|appointments?"
    r"|downloads?|documents?|docs?|links?|buttons?|errors?|typos?|mistakes?|words?|letters?|characters?|numbers?|headings?|paragraphs?|sentences?|lines|instances?|occurrences?|match(?:es)?|cells?|rows?|columns?|highlights?|comments?"
    r"|passwords?|cookies|history|settings|notifications?|subscriptions?|devices?|commands?|shortcuts|duplicates?|icons?|answers?|questions?|options|choices"
    r"|solutions?|zeros|zeroes|roots?|factors?|multiples|primes|integers|values?|permutations?|combinations?|derivatives?|equations?|variables?|functions?|classes|methods|imports|dependencies|branches|commits|bugs|todos|tasks|software|warnings|tests|sounds?|data|info(?:rmation)?|text|content|stuff|everything|things|ones|of\s+(?:it|them))$",
    re.I,
)
_CODE = re.compile(r"\b(?:python|javascript|git|repo|repository|codebase|source\s+code|homework|worksheet|equation|polynomial|factors?\s+of|solutions?\s+(?:of|to|for)|roots\s+of|zeros\s+of|prime\s+numbers)\b", re.I)
_TRAILING = re.compile(r"[\s,]+(?:too|as\s+well|also|and|in|on|all|there\s+(?:is|are)|(?:that\s+)?(?:there\s+(?:is|are)|exist)|are\s+there|ever|in\s+existence)$", re.I)


def list_ask(text: str) -> ProductAsk | None:
    """The complete list of things that is to be looked up on the web, with or without a document; None when none is."""
    if len(text) > MAX_CHARS:
        return None
    if found := product_ask(text) or _whole_list(text):
        return found
    return _whole_list(plain) if (plain := list_restated(text)) else None


def _whole_list(text: str) -> ProductAsk | None:
    if not _EVERY.search(text):
        return None
    said = _prepared(text)
    said, under = _limit(said)
    if _ACTS.search(said) or _CODE.search(said) or re.match(r"(?:how|why|where|is|are|does|can\s+i|do\s+i)\b", said, re.I):
        return None
    before = ""  # "On this page, find all ...": what was said first counts too
    for clause in _CUT_APART.split(_BROKEN.sub(" ", said)):
        words = _PLACE.sub("", clause).strip(" .,;:!?")
        if m := _ASKS.match(words):
            break
        before = f"{before} {words}"  # without "in Word"
    else:
        return None
    words = words[m.end() :]
    if _NEAR.search(re.sub(r"\bi\s+(?:want|need)\b|\bi'd\s+like\b", "", before, flags=re.I)) or _NEAR.search(re.sub(r"\bfor\s+(?:me|us|my|our)\b.*", "", words, flags=re.I)):
        return None
    if re.match(r"(?:what|which)\s+$", m[0], re.I):  # "which iPhones are all supported"
        words = re.sub(r"\s+are\s+all\b", " that are", words, count=1)
    subject = _END.sub("", words).strip(" .,;:!?")
    while (cut := _TRAILING.sub("", subject).strip(" .,;:!?")) != subject:
        subject = cut
    if not subject or len(subject) > 120 or len(subject.split()) > 16 or _POINTS.fullmatch(subject) or re.match(r"(?:of\s+)?(?:it|them|that|the\s+(?:above|same))\b", subject, re.I):
        return None
    if len(subject.split()) < 2 and not re.search(r"[A-Z\d]", subject):
        return None
    head = re.split(r"\s+(?:of|in|from|at|on|that|which|who|for|with|to|you|are|is|near|by|under|over|between|asking|asked|about|and|named|called)\b", subject)[0]
    if _NOT_THINGS.search(head):
        return None
    return _made(subject, said, 0, under)
