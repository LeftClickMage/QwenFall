""" "Heat pump report, one page please.", "uh, could you, um, do a report on coral reefs and make it exactly five pages?"

28 December: report_asks.py reads whole sentences of the usual kind. Of gemma4:26b's wordings with a length it knew 55%. What is
read here says three things in any order: a length, a word for a document, and a topic. Without a length nothing is read: "a jazz
report" can be something they have. Only asked when report_asks.py found nothing."""

from __future__ import annotations

import re

_UM = re.compile(r"(?:^|[\s,]+)(?:u+h+m*|u+m+|e+r+m*|h+m+|y'?know|you know|i mean)(?=[\s,.?!]|$)[\s,]*", re.I)
_LIKE = re.compile(r"(?:^|,)\s*(?:so\s*,?\s*)?like\s*,\s*|,\s*like\s+(?=\d|a\b|an\b|one\b|two\b|three\b|four\b|five\b)|^so\s*,\s*|\blike\s+(?=write\b|do\b|make\b)", re.I)
_LEAD = re.compile(
    r"^(?:(?:hey|hi|ok|okay|yo|so|well|please|now|just|maybe|task|robot|computer|buddy|kindly|possibly|perhaps|also)\b[\s,:]*"
    r"|(?:can|could|would|will) (?:you|u)(?: (?:please|possibly|maybe|kindly|just|like|be able to))*[\s,]+|(?:you|u) able to |i(?: was|'m|'ve been) (?:just )?thinking[\s,]*(?:of |about )?|maybe (?:you|u) could "
    r"|(?:i|we)(?:'d| would)? (?:like|love|need|want)(?: (?:you|u) to| to have| to get)? |(?:would|do) (?:you|u) mind |(?:assist|help) me (?:out )?(?:by|with) |(?:go ahead and|let's) |requesting |need )+",
    re.I,
)
_LAST = re.compile(r"[\s,]+(?:please|for me|now|thanks?(?: you)?|if (?:you|u) can|right now|asap|required|needed|(?:can|could) (?:you|u) (?:write|do|make) (?:that|it|this))$", re.I)

_NUMBER = r"(?:\d{1,2},\d{3}|\d{1,4}|an?|half an?|(?:one|two|three|four|five|six|seven|eight|nine|ten|twelve|fifteen|single)(?: (?:hundred|thousand))?|(?:a|one) (?:hundred|thousand))"
_COUNTED = rf"(?:{_NUMBER}(?: (?:to|or) {_NUMBER})?[\s-](?:full )?(?:pages?|paged|words?))(?:[\s-](?:long|total|max|count|or so|only|exactly|in length|in total))*"
_HOW = r"(?:(?:very|really|highly|quite|super|fairly) )?(?:short|brief|quick|concise|long(?:er)?|long[\s-]form|lengthy|detailed|in[\s-]depth|deep|comprehensive|extensive|exhaustive|massive|huge|thorough|descriptive|profound|full|complete|good|nice|formal|professional|simple|informative|written)"
_SIZED = re.compile(rf"(?:{_COUNTED}|{_HOW})(?![\w-])", re.I)
_DET = r"(?:(?:an?|another|some|the) )?"
_FORM = rf"(?:(?:{_COUNTED}|{_HOW})(?:\s*,\s*|\s+and\s+|\s+))"
# Each of these is a document by itself ...
_PLAIN = r"report|briefing|write[\s-]?up|dossier"
# ... and these once it is to be written, made or drawn up. "Give me a short summary" is told.
_OTHER = r"summary|overview|analysis|study|(?:study )?guide|account|explanation|description|profile|break[\s-]?down|deep[\s-]dive|information sheet|info sheet|fact sheet|documentation|doc(?:ument)?|background|run[\s-]?down|piece|text|look|exploration|discussion"
_NOUN = rf"(?P<noun>{_PLAIN}|{_OTHER})(?![\w'-])"
_WRITES = (
    r"(?:writ(?:e|ing)|make|making|creat(?:e|ing)|generat(?:e|ing)|prepar(?:e|ing)|produc(?:e|ing)|compos(?:e|ing)|draft(?:ing)?|compil(?:e|ing)|build|do|type up|type out|write up|put together|whip up|draw up|work (?:up|out)|flesh out|lay out|map out|craft|develop"
    r"|formulate|construct|assemble|design|devise|fashion|frame|format|structure|arrange|organi[sz]e|render|record|pen|script|scribble|note down)"
)
_GIVES = r"(?:give|get|send|shoot|provide|submit|have|hand|bring)"
_ORDER = rf"(?:(?:(?P<writes>{_WRITES})|(?P<gives>{_GIVES}))(?: (?:me|us))?(?: with)? )?"
_ON = r"(?:about|on|of|regarding|concerning|covering|discussing|describing|explaining|into|for|at|that provides details? on)"
_AFTER = re.compile(rf"^{_ORDER}{_DET}(?P<form>{_FORM}*){_NOUN}\s*,? {_ON} (?P<topic>\S.*)$", re.I)
_BEFORE = re.compile(rf"^{_ORDER}{_DET}(?P<form>{_FORM}*)(?P<topic>(?:[\w'-]+ ){{1,4}}?){_NOUN}$", re.I)
# "Summarize coral reefs in a short report", "do a deep dive into heat pumps with a long report"
_INTO = re.compile(rf"^(?:summari[sz]e|explain|describe|cover|explore|analy[sz]e|{_ORDER}{_DET}{_FORM}*(?:{_OTHER}) (?:of|on|into|about)) (?P<topic>\S.*?) (?:in|with|as) an? (?P<form>{_FORM}+)(?P<noun2>{_PLAIN})$", re.I)
_SURE = re.compile(rf"^make sure (?:the|my|that the) (?P<noun>{_PLAIN}) (?:on|about) (?P<topic>\S.*?) is (?P<form>\S.*)$|^make sure the (?P<topic2>(?:[\w'-]+ ){{1,4}}?)(?P<noun2>{_PLAIN}) is (?P<form2>\S.*)$", re.I)
# The length behind it: ", one page", "that is 500 words long", "and make it exactly five pages"
_BEHIND = re.compile(
    rf"(?:\s*,\s*|\s+)(?:(?:that|which)(?: is|'s| are)|and make (?:it|that)|make it|and (?:it )?should be|with an?|length|of|at|in)?\s*(?:(?:exactly|only|maybe|about|around|roughly|just|at least|at most)\s+)*"
    rf"(?P<size>{_COUNTED})$", re.I)  # fmt: skip


def _plain(text: str) -> str:
    said = re.sub(r"([,.;:!?])(?:\s*[,.;:!?])+", r"\1", " ".join(text.replace("\u2019", "'").split())).strip(" .!?")  # runs of them are slow
    before = None
    while before != said:
        before = said
        said = _UM.sub(lambda m: ", " if m.group().count(",") > 1 else " ", said)
        said = " ".join(_LIKE.sub(" ", said).split()).strip(" ,")
        said = _LAST.sub("", _LEAD.sub("", said)).strip(" ,")
    # "writing a 500-word report", "about, electric bikes"
    return re.sub(rf"\b({_ON}|a|an|me),\s+", r"\1 ", said, flags=re.I)


def read(text: str) -> tuple[str, str] | None:
    """The word for the document and its topic, as they were said; None when one of the three things is missing."""
    said, sized = _plain(text), False
    if m := _SURE.match(said):
        return (m["noun"] or m["noun2"], (m["topic"] or m["topic2"]).strip()) if _SIZED.search(m["form"] or m["form2"]) else None
    while m := _BEHIND.search(said):
        said, sized = said[: m.start()].rstrip(" ,"), True
    if m := _INTO.match(said):
        return m["noun2"], m["topic"]
    if not (m := _AFTER.match(said) or _BEFORE.match(said)) or not (sized or _SIZED.search(m["form"])):
        return None
    if not re.fullmatch(_PLAIN, m["noun"], re.I) and not m["writes"]:
        return None
    topic = m["topic"].strip()
    return None if re.search(rf"\b(?:{_PLAIN}|{_OTHER}|paper|essay|article|story|letter|poem|speech|song)$", topic, re.I) else (m["noun"], topic)
