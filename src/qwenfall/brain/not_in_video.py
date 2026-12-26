"""When YouTube's Ask panel says that a thing is not in the video.

26 December, the owner: "if the ask panel says explicitly "not in video" don't go looking through the transcript". Only the first
sentence counts, and it has to begin with who or what does not tell of it. When in doubt it is no: then the transcript is read.
"""

from __future__ import annotations

import re

_TIME = re.compile(r"\d:\d\d|\b\d{1,3}[\s-]?(?:h|m|s|hours?|min(?:ute)?s?|sec(?:ond)?s?)\b", re.I)
# What went wrong with Ask itself says nothing of the video.
_ERROR = re.compile(
    r"went wrong|try again|error occurred|having trouble|\bi(?:'m| am| was)? (?:currently )?(?:can't|cannot|can not|couldn't|could not|unable to|not able to) (?:help|access|answer|discuss|load|open|watch|process|generate)\b"
    r"|\b(?:transcripts?|captions?|subtitles?|ask|video|feature)(?: is| are)? not (?:currently )?available|\bno (?:transcript|captions?|subtitles?)\b",
    re.I,
)
_LEAD = re.compile(
    r"^(?:(?:(?:i'm |i am )?(?:very |so )?sorry|unfortunately|no(?=[,.;:])|hmm+|actually|however|but|and|(?:based on|according to|in|from) (?:the|this)(?: provided| available)? (?:video|transcript|clip)"
    r"|it (?:looks like|seems|appears)(?: that)?)\b[\s,.:;-]*)+",
    re.I,
)
_ADV = r"(?:(?:actually|explicitly|directly|specifically|really|even|ever|clearly|also|appear to|seem to|go on to) )*"
_NOT = r"(?:(?:does|do|did) not|never)"
_VIDEO = r"(?:the|this|that)(?: \w+)? (?:video|clip|transcript|recording|footage)"
_HERE = rf"(?: anywhere)? (?:in|within|during|by) {_VIDEO}"
_PEOPLE = r"(?:speakers?|hosts?|narrators?|presenters?|creators?|youtuber|author|instructor|teacher|professor|reviewer|lecturer|man|woman|person|channel|guests?|interviewer)"
_NAME = r"(?!(?:The|This|That|These|Those|It|A|An) )(?:(?:Dr|Mr|Mrs|Ms|Prof)\.? )?[A-Z][\w'-]+(?: [A-Z][\w'-]+)?"
# What a video or a person in it may leave out. "He doesn't have a car" and "it does not include a charger" are real answers.
_SPEAKS = (
    r"(?:mentions?|discuss(?:es)?|(?:talks?|speaks?) (?:about|of)|covers?|says?|explains?|shows?|address(?:es)?|specif(?:y|ies)|states?|describes?|references?|refers? to|touch(?:es)? (?:on|upon)|brings? up|reveals?"
    r"|goe?s? (?:into|over)|tells? (?:us|you|viewers|the viewers?)|answers? (?:that|this|the|your) question|(?:gives?|provides?) (?:any |the |a |an |more |exact |specific )*(?:details?|information|explanation|price|number|date)|disclos(?:e|es)|clarif(?:y|ies)|indicates?|identif(?:y|ies))"
)
_HOLDS = r"(?:contains?|includes?|provides?|features?|gives?|have|has|answers?|lists?|names?|offers?|details?|focus(?:es)? on|tells?)"
_ANY = r"(?:(?:specific|explicit|direct|clear|dedicated|particular|single|such|further|other|real|actual) )?"
_THING = rf"(?:mentions?|references? to|discussions? (?:of|about|on)|(?:parts?|sections?|segments?|chapters?|scenes?|moments?)(?! in an?\b)|(?:information|info|details?)|timestamps?|(?:point|place|time)s? (?:in {_VIDEO}|where|when)|(?:explanation|talk|content)s? (?:of|about|on|in {_VIDEO}))"
_TOLD = r"(?:mentioned|discussed|talked about|addressed|specified|stated|brought up|referenced|disclosed|explained)"
_THERE = r"(?:covered|shown|included|provided|featured|answered|described|given|named|listed|revealed|found|present|(?:a )?part|a (?:topic|subject|part))"
_TOPIC = r"(?:(?:this|that|it)|(?:this|that|the|your) (?:\w+ )?(?:topic|subject|question|detail|information|part|section))"
_ABSENT = re.compile(
    "(?:"
    + "|".join(
        [
            rf"(?i:{_VIDEO} {_NOT} {_ADV}(?:{_SPEAKS}|{_HOLDS}))\b",
            rf"(?i:{_VIDEO} (?:makes?|contains?|has|includes?|provides?|gives?|offers?) no {_ANY}{_THING})\b",
            rf"(?i:(?:he|she|they|(?:the|this) (?:\w+ )?{_PEOPLE}) {_NOT} {_ADV}{_SPEAKS})\b",
            rf"(?i:it {_NOT} {_ADV}(?:mention|discuss|cover|talk about|address))\b",
            rf"(?:{_NAME}) (?i:{_NOT} {_ADV}{_SPEAKS})\b(?!.*,)",
            rf"(?i:there (?:is|are|was|were) (?:no|not (?:a|an|any)) {_ANY}{_THING})(?!\w)",
            rf"(?i:no {_ANY}(?:mention|part|section|segment|scene|moment|timestamp|information)\b.{{0,80}}?\b(?:video|exists?|available|found|given|mentions?|discuss(?:es)?|talks?))\b",
            r"(?i:i (?:(?:could|can|did|do) not|cannot|(?:was|am) (?:unable|not able) to) (?:find|see|locate|identify)\b.{0,160}?\b(?:video|transcript|mention|part|section|segment|moment|where))\b",
            rf"(?i:(?:nowhere|at no point)\b.{{0,40}}?\b(?:does|do|did|is|are)\b.{{0,60}}?\b(?:{_SPEAKS}|{_TOLD}|{_THERE}))\b",
            rf"(?i:[^,;.]{{1,160}}? (?:(?:is|are|was|were) (?:not|never)|{_NOT}) {_ADV}(?:{_TOLD}(?:{_HERE})?|(?:{_THERE}|come up){_HERE}|(?:in|part of) {_VIDEO})[.!]?)$",
            rf"(?i:{_TOPIC} (?:is|was) (?:not|never) {_ADV}{_THERE}[.!]?)$",
            rf"(?i:not (?:(?:{_TOLD}|{_THERE})(?:{_HERE})?|in {_VIDEO})[.!]?)$",
            r"(?i:n/?a|none|not applicable)[.!]?$",
        ]
    )
    + ")"
)
# "Not until the end", "not just the price": it is there. "..., the host says": something that he said.
_THERE_AFTER_ALL = re.compile(
    rf"\buntil\b|\b(?:not|never) (?:just|only|merely)\b|^(?:he|she|they)\b.*\bbecause\b|\bas\b.{{1,60}}\bbut\b|, (?:he|she|they|(?:the|this) (?:\w+ )?{_PEOPLE}) (?:says?|said|warns?|points? out|explains?|concludes?|notes?|adds?|argues?)\b|, (?:according to (?!(?:the|this) (?:video|transcript))|so\b)",
    re.I,
)
_SENTENCE = re.compile(r"(?<!\bDr)(?<!\bMr)(?<!\bMs)(?<!\bMrs)(?<!\bProf)[.!?][\"')]? (?=[A-Z])")


def says_absent(answer: str) -> bool:
    """Ask's answer says outright that what was asked for is not in the video."""
    text = " ".join(answer[:2000].replace("\u2019", "'").split())[:600]
    text = re.sub(r"\b(is|are|was|were|do|does|did|could)n't\b", r"\1 not", text, flags=re.I)
    text = re.sub(r"\bcan't\b", "cannot", text, flags=re.I)
    text = re.sub(r"\b(there|it|that)'s\b(?= n)", r"\1 is", text, flags=re.I)
    if not text or _TIME.search(text) or _ERROR.search(text):
        return False
    first = _SENTENCE.split(_LEAD.sub("", text), maxsplit=1)[0]
    return not _THERE_AFTER_ALL.search(first) and _ABSENT.match(first) is not None
