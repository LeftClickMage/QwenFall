""" "Put this summary into a new note", said after a summary or an answer.

26 December: the 4B was asked to say that again as a known command, wrote "summarize this video", and the video was
summarized once more. What is meant is known already: the text that the user just got. So no model is asked, and the
session types what it kept (server/session.py, `start_note`).

Only a request that is about that text and nothing else gets here. One with its own words ("a new note about the trip"),
with a source ("the summary of this video"), with more to do, or for another app is read as before."""

from __future__ import annotations

import re

from .wordings import casual, without_reasons

KEPT_S = 30 * 60  # how long "this summary" can be about the last one
MAX_KEPT_CHARS = 20_000

_HELLO = r"(?:(?:hey|hi|ok|okay|alright|all right|great|perfect|nice|good|cool|awesome|thanks|thank you|yes|yeah|now|then|and|so|also|next|just|please|actually|um+|uh+)\s+)*"
_ASKS = r"(?:(?:can|could|would|will) you\s+|would you mind\s+|i(?: would|'d)? (?:want|need|like) you to\s+|i(?: would|'d) like to\s+|i (?:want|need) to\s+|let's\s+|let us\s+|go ahead and\s+|help me\s+|(?:can|could|may) (?:i|we)\s+)?"
_POLITE = _HELLO + _ASKS + r"(?:(?:please|just|also|now|then|maybe|quickly|go ahead and|go and)\s+)*"
_AFTER = r"(?:\s+(?:please|pls|would you|will you|alright|okay|ok|for me|for later|now|right now|too|as well|instead|thanks|thank you|if you can|real quick|quickly|so (?:that )?i (?:can|could) (?:read|see|look at|find|have) it(?: again)?(?: later)?|so (?:that )?i (?:don't|do not) (?:lose|forget) it))*"

# What QwenFall wrote. The words of the second list can also be something on the page, so they need "that", "your" or "you gave me".
_OURS = r"(?:summ[ae]r(?:y|ies|ization)|recap|overview|answers?|response|reply|explanation|breakdown|take-?aways?|(?:key |main |bullet )?points)"
_ALSO = rf"(?:{_OURS}|text|paragraphs?|list|steps|instructions|info|information|results?|findings|definition|translation|comparison|poem|story|essay|notes|facts?|solution)"
_KIND = r"(?:(?:whole|entire|full|complete|last|latest|previous|short|brief|quick|little|nice|same|video|video's|new|ai|gemini|gemini's)\s+)*"
_YOU_DID = r"(?:(?:that |which )?you(?:'ve| have)? (?:just |already )?(?:gave|given|made|wrote|written|said|told|did|generated|created|came up with|showed|shown|found|got|provided|produced)(?: (?:to )?(?:me|us|for me))?(?: (?:just now|before|earlier))?)"
_FROM_BEFORE = r"(?:from (?:before|earlier|just now|above)|above|here|there|(?:in|from) the (?:ask )?panel)"
_THING = (
    rf"(?:(?:all (?:of )?)?(?:this|that|these|those|the|your) {_KIND}{_OURS}(?: (?:{_YOU_DID}|{_FROM_BEFORE}))?"
    rf"|(?:all (?:of )?)?(?:this|that|these|those|the) {_KIND}{_ALSO} {_YOU_DID}"
    rf"|(?:all (?:of )?)?(?:that|those|your) {_KIND}{_ALSO}"
    rf"|(?:what|everything|all|whatever) {_YOU_DID}|everything|(?:all of it|(?:the|this|that) (?:whole|entire|full) (?:thing|text))"
    r"|(?:all (?:of )?)?(?:it|this|that|these|those|them)(?: all)?)"
)

_APP = r"(?:(?:the |my |a )?(?:(?:apple|mac|iphone)(?:'s)? )?notes?(?: app(?:lication)?| apps))"
_NEW = r"(?:(?:a|an|another|one|some)(?: (?:brand )?(?:new|fresh|blank|empty|separate|different|quick))? notes?(?: page)?|(?:a )?new notes?(?: page)?)"
_IN = r"(?:in ?to|in|to|on ?to|on|inside(?: of)?|within|as|under|using|with|through|via)"
_NOTES = rf"(?:{_APP}|(?:my |the )?(?:apple )?notes)"
_PLACE = rf"(?:{_IN} (?:{_NEW}(?: {_IN} (?:{_NOTES}|the app))?|{_NOTES}(?:,? (?:{_IN} |and (?:make|create|start) (?:it )?)?{_NEW})?))"

_PUTS = r"(?:put|puts|putting|save|saving|write|writing|add|adding|paste|copy|store|type|insert|place|stick|jot|drop|throw|move|transfer|send|export|enter|record|keep|log|include|get|have|take|note|stash|pop|dump|toss|clip|slide|capture|file|post|scrap|transcribe|ensure|embed|tuck|organi[sz]e|assemble|compile|archive|saving|adding|storing|park|memo|draft)"
_MAKES = r"(?:make|making|create|creating|start|open|write|draft|take|add|do|generate|get|gimme|give me)"
_THERE = r"(?:(?: (?:in|inside|into|on) (?:it|there|that|that note|the note)| there| here| down| in)?)"

_ASKED = re.compile(
    _POLITE
    + rf"(?:(?:(?:open|go to|switch to|launch)(?: up)? {_NOTES} (?:and |then |and then ))?"
    + rf"(?:{_PUTS}(?: (?:down|out|up))? {_THING}(?: (?:down|out|up|over))?(?: for me)? {_PLACE}"  # "put this summary into a new note"
    + rf"|{_PUTS}(?: down)? {_PLACE} {_THING}"
    + rf"|{_PLACE} (?:(?:please|just|can you|could you) )*{_PUTS}(?: down)? {_THING}(?: down)?"
    + rf"|{_MAKES}(?: up)?(?: me)? {_NEW}(?: (?:in|on|using) {_NOTES})? (?:with|of|out of|from|for|containing|that has|that says|and|then|and then|to)(?: (?:{_PUTS}|have))?(?: down)? {_THING}{_THERE}"
    + rf"|(?:turn|make|convert|change) {_THING} (?:in ?to )?{_NEW}(?: in {_NOTES})?"
    + rf"|(?:note|jot) (?:{_THING} down|down {_THING})"
    + rf"|(?:i|we)(?: would|'d)? (?:want|need|like) {_THING} (?:saved |written(?: down)? |put |added |copied )?{_PLACE})"
    + rf"|{_THING} {_PLACE}|(?:open|go to)(?: up)? {_NOTES} (?:and |then |and then ){_PUTS}(?: down)? {_THING})"
    + _AFTER,
    re.I,
)


# As speech recognition writes it: "in two a new note", "a new no", "the some re", "but this summary into ...".
_HEARD = [
    (re.compile(p, re.I), to)
    for p, to in (
        (r"\b(?:uh+|um+|erm?|hmm+)\b", " "),
        (r"(?<=you) like(?= \w)", ""),
        (r"\bin ?(?:two|too)\b", "into"),
        (r"\banew\b", "a new"),
        (r"\bnew (?:no|know|node|nope|nose)\b(?=\W*$)", "new note"),
        (r"\b(?:some re|some mary|some every|sum ?mary|summ?ery)\b", "summary"),
        (r"^(\W*)but (?=th|it\b)", r"\1put "),
    )
]


def _plain(text: str) -> str:
    said = re.sub(r"[,;:.!?\"\u201c\u201d]+(?=\s|$)|[\"\u201c\u201d]", " ", text.replace("\u2019", "'"))
    for pattern, to in _HEARD:
        said = " ".join(pattern.sub(to, said).split())
    return said


_THIS_TEXT = re.compile(r"\b(?:this|that|the|these|those) (?:text|info|information|content|material|stuff|details)\b", re.I)
# What it is for, behind a whole request: "... so I can find it later", "... for my records". 26 December, wordings of
# gemma4:26b: 68 of 253 were missed, nearly all by this. With "and" or "then" there may be more to do.
_REASON = re.compile(
    r"\s+(?=(?:so(?: that)?|because|since|as|in case) (?:i|we|it|it's|its|they|this|that|the|my)\b|(?:for|in) (?:my|our|future|later|safe|easy|quick|permanent)\b"
    r"|to (?:keep|save|help|serve|refer|have|review|read|study|stay|remember|look|use|preserve|make sure)\b)",
    re.I,
)


def wants_note(text: str, fresh: bool = False) -> bool:
    """The whole request is: the text that I just got, into a new note. `fresh`: there is such a text, so "this info" is it, too;
    else that may be something on the page."""
    said = _plain(text)
    if not 0 < len(said) <= 200:
        return False
    if _wants(text, fresh):
        return True
    ends = [m for m in _REASON.finditer(said) if not re.search(r"\b(?:and|then)\b", said[m.end() :], re.I)]
    if any(_wants(said[: m.start()], fresh) for m in ends) or any(_wants(way, fresh) for way in without_reasons(said, whole=True)[1:]):
        return True
    # "Save to my notes app", right after an answer: that is what there is to save.
    return fresh and re.fullmatch(rf"{_POLITE}(?:save|add|put|send|copy) (?:in ?to|to|in) {_NOTES}{_AFTER}", said, re.I) is not None


def _wants(text: str, fresh: bool) -> bool:
    said = _plain(text)
    if _ASKED.fullmatch(said) or _ASKED.fullmatch(said := _plain(casual(text))):
        return True
    said = re.sub(r"\bis saved as\b", "as", re.sub(r"\bin my app$", "", said)).strip()
    said = re.sub(rf"^(?={_NEW} (?:with|for|from|of)\b)", "make ", re.sub(r"^new note\b", "a new note", said, flags=re.I), flags=re.I)
    said = re.sub(r" (?:using|containing) (?=this\b|that\b|the\b)", " with ", re.sub(r"\ba note of\b", "a new note of", said, flags=re.I), flags=re.I)
    return _ASKED.fullmatch(_THIS_TEXT.sub("this", said) if fresh else said) is not None


def on_one_line(text: str) -> str:
    """Without line breaks, which count as Return in the safety gate: it would ask before each."""
    out = ""
    for line in filter(None, (re.sub(r"^\s*[-*\u2022]\s+", "", x).strip() for x in text.splitlines())):
        out += (" " if out[-1:] in tuple(".:;,!?") else "; ") * bool(out) + line
    return out
