"""A fact about a thing in the open video that the video does not tell: its name is taken, and the name is looked up.

28 December, the owner: "I asked about how much the crane in a video costs. it asked the gemini ask panel, which told the AI it
wasn't listed in the video, but it stopped there. I want it to look at the gemini ask panel, for the name of the crane, which it was
given. then use the name to use lookup to find the price." The panel had said "It is the Teris 26ft (8m) manual telescopic crane"
a minute before, then "The cost is not listed in the search results".

  wanted(question)        what is asked, and of which thing; None for every other question
  missing(fact, answer)   the panel's answer does not have it
  name_in(text, noun)     the thing's name in something that was said about this video
  said_name(answer)       the name out of the answer to `name_question`

No model is asked.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .not_in_video import says_absent


@dataclass(frozen=True)
class Fact:
    what: str  # price | shop | weight | released | specs
    noun: str  # "crane", "camera rig"; "" for "it"


_END = " Answer in a concise way."
_DET = r"(?:(?:the|this|that|these|those|his|her|their|a|an)\s+)"
_X = r"(?P<x>.+?)"
_MONEY_VERB = r"(?:cost|costs|go\s+for|sell\s+for|run|retail\s+for|worth)"
_ASKS = [
    ("weight", rf"how\s+much\s+(?:(?:does|do|would|will)\s+)?{_X}\s+weighs?|how\s+heavy\s+(?:is|are)\s+{_X.replace('<x>', '<y>')}|what(?:'s|\s+is)\s+the\s+weight\s+of\s+{_X.replace('<x>', '<z>')}"),
    ("shop", rf"where\s+(?:(?:can|could|do|would|should)\s+(?:i|you|we|one)|to)\s+(?:buy|get|order|purchase)\s+{_X}|where\s+(?:is|are)\s+{_X.replace('<x>', '<y>')}\s+(?:sold|for\s+sale)"),
    ("price", rf"how\s+much\s+(?:money\s+)?(?:(?:does|do|did|would|will|is|are|was|were)\s+)?{_X}\s+{_MONEY_VERB}|how\s+much\s+(?:money\s+)?(?:is|are|does|do)\s+{_X.replace('<x>', '<y>')}(?:\s+(?:go\s+for|cost))?"
              rf"|what\s+(?:does|do|would)\s+{_X.replace('<x>', '<z>')}\s+cost|(?:(?:what(?:'s|\s+is|\s+are)|tell\s+me|find(?:\s+out)?|get|check)\s+)?(?:the\s+)?(?:price|cost)\s+(?:of|for)\s+{_X.replace('<x>', '<w>')}|what(?:'s|\s+is)\s+{_X.replace('<x>', '<v>')}(?:'s)?\s+price"),
    ("released", rf"when\s+(?:was|were|did|will|is)\s+{_X}\s+(?:(?:first\s+)?(?:released|launched|come\s+out|go\s+on\s+sale)|coming\s+out)|what(?:'s|\s+is)\s+the\s+release\s+date\s+(?:of|for)\s+{_X.replace('<x>', '<y>')}"),
    ("specs", rf"(?:what\s+(?:are|is)|tell\s+me|find(?:\s+out)?|get)\s+(?:the\s+)?(?:specs|specifications|dimensions|measurements)\s+(?:of|for|on)\s+{_X}|how\s+(?:big|tall|wide|long)\s+(?:is|are)\s+{_X.replace('<x>', '<y>')}"),
]  # fmt: skip
_ASKS = [(what, re.compile(rf"(?:{rx})$", re.I)) for what, rx in _ASKS]
_LEAD = re.compile(
    r"^(?:(?:and|so|also|then|please|ok|okay|hey|um+|uh+)[\s,]+|(?:can|could|would|will)\s+you\s+|please\s+|(?:find\s+out|figure\s+out|tell\s+me|see|check|look\s+up|search\s+for|find)\s+(?=(?:how|where|when|what|the\s+(?:price|cost|specs|weight))\b))+",
    re.I,
)
_IN_VIDEO = re.compile(r"\s*\b(?:(?:shown|seen|used|featured|mentioned)\s+)?(?:in|from|on)\s+(?:the|this|that)\s+(?:youtube\s+)?(?:video|clip|vid)\b|\s*\b(?:in|from)\s+(?:it|here)$", re.I)
_USED = re.compile(r"\s+(?:(?:that|which)\s+)?(?:(?:he|she|they)(?:'s|'re|\s+is|\s+are)?\s+(?:using|uses?|used|has|have|holding|shows?|showing|bought|built)\b|(?:shown|used|featured|mentioned)\b).*$", re.I)
# Not a thing: what doing something costs, what somebody paid, the video itself.
_NOT_A_THING = re.compile(r"\b(?:to|pay|paid|spend|spent|make|made|video|clip|episode|channel|i|you|we|he|she|they|if|when|did)\b", re.I)
_PRONOUN = re.compile(r"(?:it|this|that|these|those|them|one|this\s+one|that\s+one|that\s+thing|this\s+thing)", re.I)


def _plain(question: str) -> str:
    said = " ".join(question.replace("\u2019", "'").removesuffix(_END).split()).strip(" .?!,")
    return _IN_VIDEO.sub("", _LEAD.sub("", said)).strip(" .?!,")


def wanted(question: str) -> Fact | None:
    said = _plain(question)
    if not said or len(said) > 200:
        return None
    for what, rx in _ASKS:
        if m := rx.match(said):
            x = _USED.sub("", next(g for g in m.groups() if g is not None)).strip(" ,")
            if _PRONOUN.fullmatch(x):
                return Fact(what, "")
            x = re.sub(rf"^{_DET}", "", x, flags=re.I)
            x = re.sub(r"^(?:[\w-]+'s)\s+", "", x)  # "this guy's rig"
            if not x or len(x.split()) > 5 or _NOT_A_THING.search(x):
                return None
            return Fact(what, x.lower())
    return None


def of_the_video(question: str) -> bool:
    """It points at what is shown: "the crane in the video", "this camera", "it"."""
    said = " ".join(question.split())
    return bool(_IN_VIDEO.search(said) or re.search(r"\b(?:this|that|these|those)\b", said, re.I))


_MONEY = re.compile(r"[$\u20ac\u00a3\u00a5]\s?\d|\b\d[\d,.]*\s?(?:dollars?|euros?|pounds?|usd|eur|bucks|grand)\b", re.I)


def names_a_price(text: str) -> bool:
    return _MONEY.search(text) is not None


_UNKNOWN = re.compile(
    r"(?:\bnot\b|n't\b|\bnever\b|\bno\b|\bunable\b)[^.]{0,70}?\b(?:listed|mentioned|stated|specified|provided|given|disclosed|available|included|found|discussed|shown|say|says|mention|list|information|details|find|have|know|determine|specify|provide|state)\b"
    r"|\b(?:unknown|unspecified|unclear)\b",
    re.I,
)


def missing(fact: Fact, answer: str) -> bool:
    """The panel's answer does not have what was asked for. A price that it names is one, whatever else it says."""
    if fact.what == "price" and _MONEY.search(answer):
        return False
    first = " ".join(re.split(r"(?<=[.!?])\s+", " ".join(answer.split()))[:2])
    return says_absent(answer) or bool(_UNKNOWN.search(first))


_WORD = r"[A-Za-z0-9][\w'./+-]*|\([\w .'\u2033\"/+-]{1,12}\)"
_STOP = frozenset("with of to and or in on for is are was were that which by from at as his her their its it he she they shot video get got use uses used using very".split())


def _named(words: str) -> bool:
    return any(c.isupper() or c.isdigit() for c in words)


def _tidy(name: str) -> str:
    name = " ".join(name.split()).strip(" .,;:!?\"'\u201c\u201d*")
    return re.sub(r"^(?:the|a|an)\s+", "", name, flags=re.I)


def name_in(text: str, noun: str) -> str:
    """ "It is the Teris 26ft (8m) manual telescopic crane." -> "Teris 26ft (8m) manual telescopic crane". A name has a capital
    or a number in it: "a small crane" is none."""
    text = " ".join(text.replace("\u2019", "'").replace("**", "").split())
    if not noun:  # "how much does it cost": what the last answer said that it is
        m = re.search(r"\b(?:it|this|that)(?:'s|\s+is)\s+(?:the|a|an)\s+(?P<n>[^.!?]{2,80}?)(?=[.!?]?$|[.!?]\s|,)", text, re.I)
        return _tidy(m["n"]) if m and _named(m["n"]) else ""
    head = re.escape(noun.split()[-1])
    for m in re.finditer(rf"\b(?:the|a|an)\s+(?=(?P<n>(?:(?:{_WORD})\s+){{0,8}}?{head}s?(?![\w-])))", text, re.I):
        words = m["n"].split()
        if len(words) > 1 and not _STOP & {w.lower() for w in words[:-1]} and _named(" ".join(words[:-1])):
            return _tidy(m["n"])
    # "The crane is the Teris TC-26.", "the camera he uses is a Sony FX3"
    m = re.search(rf"\b{head}s?\b[^.!?]{{0,30}}?\b(?:is|called|named)\s+(?:(?:the|a|an)\s+)?(?P<n>(?-i:[A-Z])[\w'./+-]*(?:\s+(?:(?-i:[A-Z0-9])[\w'./+-]*|\([\w .]{{1,10}}\))){{0,6}})", text, re.I)
    return _tidy(m["n"]) if m else ""


def name_question(fact: Fact) -> str:
    return f"What is the exact name and model of the {fact.noun or 'main product'} in this video? Reply with only the name."


def said_name(answer: str) -> str:
    """The name out of the panel's answer to `name_question`; "" when it has none."""
    text = " ".join(answer.replace("\u2019", "'").replace("**", "").split())
    if not text or says_absent(text) or _UNKNOWN.search(text):
        return ""
    text = re.split(r"(?<=[\w)])[.!?](?:\s|$)", text, maxsplit=1)[0]
    text = re.sub(r"^(?:(?:the|this)\s+[\w -]{1,30}?(?:\s+(?:in|shown in) (?:the|this) video)?\s+(?:is|appears to be)\s+|(?:it|this|that)(?:'s|\s+is|\s+appears to be)\s+|(?:exact )?name(?: and model)?\s*:\s*)", "", text, flags=re.I)
    name = _tidy(text)
    return name if len(name) <= 80 and len(name.split()) <= 12 and _named(name) else ""


_LOOK = {"price": "How much does the {} cost", "shop": "Where can I buy the {}", "weight": "How much does the {} weigh", "released": "When was the {} released", "specs": "What are the specifications of the {}"}
_OF = {"price": "the price of", "shop": "where to buy", "weight": "the weight of", "released": "the release date of", "specs": "the specifications of"}


def look_up_question(fact: Fact, name: str) -> str:
    return _LOOK[fact.what].format(name)


def asks_the_price(question: str) -> bool:
    """One of `look_up_question` about a price."""
    before, after = _LOOK["price"].split("{}")
    return question.startswith(before) and question.endswith(after)


def not_found(fact: Fact, name: str) -> str:
    return f"I could not find {_OF[fact.what]} the {name}"


def no_name(fact: Fact) -> str:
    return f"I could not find out the name of the {fact.noun or 'thing'} in this video, so I did not look up {_OF[fact.what].removesuffix(' of').replace('where to buy', 'where to buy it')}."
