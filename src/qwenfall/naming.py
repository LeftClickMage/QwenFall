"""Words added to the names of files: "rename these three PDFs to have December
22 at the end", "put Draft in front of the essay's name". The old name stays.

22 December 2026: no rule read it, so the small model typed the new names into
Finder without a name being open. And "rename the essay to have Final at the
end" would have called it "have Final at the end".

  asked(text)       Added(what, words, end, count), or None when something else is asked
  added(name, ...)  the new name
"""

import re
from dataclasses import dataclass
from datetime import date

_NUMBERS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}
_COUNT = rf"(?:\d{{1,2}}|{'|'.join(list(_NUMBERS)[1:])})"
_NAME = r"(?:(?:file ?|folder ?|document ?)?(?:name|title|filename)s?)"
_END = r"(?:(?:very |tail )?(?:end|back)|ending|suffix)"
_FRONT = r"(?:(?:very )?(?:beginning|start|front|head)|prefix)"
_THEIR = rf"(?:(?:of|for|to|on|in|from) (?:it|them|that|each(?: one)?|(?:it'?s|their|his|the|these|those|each|every|all(?: of)?(?: the| their)?)(?: (?:old|current|existing|original|own))? ?{_NAME}?))"
# "at the end (of the name)", "to the end", "in front (of it)", "after the name"
_PLACE = (
    rf"(?:(?:right |just )?(?:at|to|on|onto|in|into|as|with|by) (?:the |a |its |their )?(?:(?P<e%d>{_END})|(?P<f%d>{_FRONT})))"
    rf"|(?:right |just )?(?:(?P<ea%d>after)|(?P<fb%d>before|in front of|ahead of)) (?:the |its |their |each |every |all (?:the )?)?(?:(?:old|current|existing|original) )?(?:{_NAME})"
)


def _place(n: int) -> str:
    return f"(?:{_PLACE % (n, n, n, n)})"


_ADDS = r"(?:add|put|append|attach|stick|place|insert|include|slap|throw|tack|write|type|pop|toss|drop|prepend|prefix|suffix|set|have|get|give|want|need|use|tag)"
_GERUNDS = {"add": "add", "putt": "put", "append": "append", "attach": "attach", "stick": "stick", "plac": "place", "insert": "insert", "includ": "include", "tack": "tack", "slapp": "slap", "throw": "throw", "prepend": "prepend", "prefix": "prefix", "renam": "rename", "chang": "change", "edit": "edit", "updat": "update", "mak": "make", "giv": "give", "end": "end", "start": "start", "writ": "write"}
_THESE = r"(?:(?:for |with |on )?(?P<what>(?:all (?:of )?)?(?:these|those|this|that|the (?:selected|highlighted)|my selected|the (?:three|two|four|five) selected)(?: [^,]{1,40}?)?),?)"
_RENAMES = r"(?:re-?name|change|edit|update|modify|fix|adjust|name|title|label|call|make|set)"
_SO = r"(?:to have|to include|to say|to read|to end (?:with|in)|to start with|to begin with|to be|to|so (?:that )?(?:it|they|the names?|each|all of them)(?: all| each)? (?:has|have|says?|reads?|ends? (?:with|in)|starts? with|begins? with|includes?|contains?|gets?)|by (?:adding|putting|appending|sticking|placing|attaching|including)|and (?:add|put|append|stick|place|attach|include|tack|slap|throw|write|type|have)|with|having|adding|putting|to add|to put|to append|to end up with)"
_POLITE = re.compile(
    r"^(?:(?:hey|hi|yo|ok|okay|so|alright|um+|uh+|er+m*|well|please|now|just|quickly|quick|real quick|excuse me|sorry|dude|bro|man|buddy|listen|look|assistant|computer)[\s,.!]+)+"
    r"|^(?:would you (?:mind|be able to|be willing to|be so kind(?: as)? to)|do you mind|(?:would|will|is) it (?:be )?(?:possible|ok|okay|alright|all right|fine|cool)(?: (?:for you|if you))?(?: to)?|(?:can|could|would|will|may|might) (?:you|i|we)(?: (?:please|just|maybe|possibly|kindly|quickly|like|have you|ask you to|get you to|help me(?: to)?|be able to|be so kind(?: as)? to))*|is it possible to|is there a way to|how do i|help me(?: to)?|i(?:'d| would) (?:like|love|want|prefer|appreciate it if)(?: you| for you)?(?: could| would)?(?: to)?|i (?:just |really )?(?:want|need|wanna|gotta|have)(?: you)?(?: to)?|(?:we|you) (?:need|have|should|must) (?:to )?|let'?s|go ahead and|(?:make sure|ensure)(?: to| that| you)?|please|kindly|just|quickly|try to|gonna need you to)[\s,]+",
    re.I,
)
_TAIL = re.compile(
    r"[\s,.!?]+(?:please|thanks?(?: you)?(?: (?:so|very) much| a lot)?|for me|okay|ok|now|right now|real quick|quickly|if (?:you can|possible|that's ok(?:ay)?|you could|you don'?t mind)|would you|will you|could you|can you|asap|dear|man|bro|dude|yeah|you know|or something|will ya|alright|too|as well|instead|all at once|at once)[\s.!?]*$",
    re.I,
)
_FILLER = re.compile(r"(?<![\w'])(?:u+m+|u+h+|e+r+m*|hmm+|you know|i mean|(?<!would )(?<!'d )like)(?![\w'])[\s,.]*(?:\.\.\.)?\s*", re.I)
_THE_WORDS = re.compile(r"^(?:just |simply )?(?:(?:the|a|an) )?(?:(?:words?|text|phrase|label|tag|suffix|prefix|date|name|note|number|string|term|part|bit)(?: (?:that says|saying|called|of))?|(?:that )?(?:says|saying))[\s:,]+(?=\S)", re.I)
_TODAY = re.compile(r"(?:(?:the )?(?:today'?s|current) date|the date (?:of )?today|the date)", re.I)
# What has a name in Finder. "the end of the essay" is a text, "the end of the essay's name" is not.
_ELSE = re.compile(
    r"\b(?:replace|remove|delete|take (?:off|out|away)|get rid of|erase|cut|strip|sort|scroll|calendar|page|paragraph|sentence|line|list|comment|chapter|column|row|slide|playlist|event|reminder|letter|email|message|note|queue|track|song|video clip|insert a|instead of|folder called|new folder)\b", re.I
)  # fmt: skip


@dataclass(frozen=True)
class Added:
    what: str  # "these pdfs", "the essay", "" for what is selected
    words: str
    end: bool = True
    count: int = 0  # "these three PDFs"


def _clean(said: str) -> str:
    said = " ".join(said.replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"').replace("\u2026", " ").replace("...", " ").split())
    said = " ".join(_FILLER.sub("", said).split())
    said = re.sub(r"\b(\w+(?: \w+){0,2})[, ]+\1\b", r"\1", said, flags=re.I)  # "the the end", "of these, these"
    while (m := _POLITE.match(said)) and m.end() < len(said):
        said = said[m.end() :]
    while (m := _TAIL.search(said)) and m.start():
        said = said[: m.start()]
    said = re.sub(r"^(\w+)ing\b", lambda m: _GERUNDS.get(m[1].lower(), m[0]), said)  # "would you mind adding"
    return said.strip(" ,.!?")


def _named(words: str) -> str | None:
    """The words to add, without what is said around them."""
    words = words.strip(" ,.:;!?")
    if words.count('"') % 2:
        return None  # 'ditch the "Final': a verb that is not known here came with it
    if "?" in words:
        words = words.rsplit("?", 1)[1].strip()  # 22 December: "to have 1222? December 22 at the end": said again, right this time
    words = _THE_WORDS.sub("", words, count=1).strip(" ,.:;\"'")
    if _TODAY.fullmatch(words):
        return f"{date.today().month}/{date.today().day}"
    if re.match(r"(?:the|an?|another|some|one more|my|your|this|that|these|those)\b(?=.)", words, re.I):
        return None  # "a line at the end of this document"
    if re.search(r"\b(?:at|the|to|in|on|of|for|added|right|very|also|and)$|^(?:mind|rid|get|move|ensure|use|using|tag|let|see|check|find|keep|show|tell|open|copy|say|says|look|go|come|ditch|drop|lose|kill|scrap|wipe|clear|bump|shove|i|we|you|please|request|\w+ of|delete|remove|take|what\S*|who|where|how|why|not|don't|never|is|are|do|does)\b|^\w+ing the\b", words, re.I):
        return None  # another form reads it better, or it is something else
    if not words or len(words) > 60 or len(words.split()) > 7 or re.search(r"\b(?:name|names|file|files|them|it|these|those|this|something|end|beginning|called)\b", words, re.I):
        return None
    return words


def _whose(words: str) -> tuple[str, int] | None:
    """What is renamed, and how many they said."""
    words = re.sub(rf"(?:'s|s'|')?(?: |^)(?:(?:old|current|existing|original) )?{_NAME}$", "", words.strip(" ,.'"), flags=re.I).strip(" ,.'")
    words = re.sub(r"^(?:(?:the )?(?:name|title|filename|file name)s? (?:of|for|on) |(?:to|of|for|on|in) )", "", words, flags=re.I)
    words = re.sub(r"^(?:all|each|every(?: one)?|both)(?: of)? (?=these|those|the|my|them|selected)", "", words, flags=re.I)
    words = re.sub(r"\b(?:that|which) (?:i(?:'ve| have)? |are |is )(?:currently |already |just )?(?:selected|highlighted|picked)$|\bi(?:'ve| have)? (?:just )?(?:selected|highlighted|picked)$", "that are selected", words, flags=re.I)
    count = 0
    if m := re.search(rf"\b(?:these|those|the|my|selected)\s+(?P<n>{_COUNT})(?=\s)", words, re.I):
        count = int(m["n"]) if m["n"].isdigit() else _NUMBERS[m["n"].lower()]
        words = f"{words[: m.start('n')]}{words[m.end('n') :].strip()}"
    if re.search(r"\b(?:selected|highlighted|picked)\b", words, re.I) or re.fullmatch(r"(?:it|them|these|those|this|that|this one|that one|these ones|those ones|(?:these|those|this|that|the|my) (?:things?|items?|guys|selections?|group|batch|bunch|stuff))?", words, re.I):
        kind = re.search(r"\b(pdf|photo|picture|image|video|document|folder|file)s?\b", words, re.I)
        words = f"these {kind[1]}s" if kind else ""
    return words, count


_W, _X = r"(?P<what>.+?)", r"(?P<words>.+?)"
_FORMS = [
    # rename these PDFs to have December 22 at the end (of it)
    rf"{_RENAMES} {_W} {_SO} {_X},? {_place(1)}(?: {_THEIR})?",
    # rename these PDFs to end with December 22; so that they start with Draft
    rf"{_RENAMES} {_W} (?:to|so (?:that )?(?:it|they)(?: all)?|and (?:have|make|let) (?:it|them)) (?:(?P<e2>ends?|finish(?:es)?)|(?P<f2>starts?|begins?)) (?:with|in|on|by) {_X}",
    # at the end of these files' names, add December 22
    rf"{_place(1)} (?:of|for|on) {_W},? (?:please |just |you can |can you |could you )*{_ADDS} {_X}",
    # for these, put December 22 at the end
    rf"{_THESE} (?:please |just |can you |could you |i want you to |i need you to |you should |go ahead and )*{_ADDS} {_X} {_place(1)}(?: {_THEIR})?",
    # make Draft the prefix for these; put Draft first
    rf"(?:make|use|have|put|set) {_X} (?:as )?(?:the |a )?(?:(?P<f2>prefix|first (?:words?|part|thing)|start|beginning|first)|(?P<e2>suffix|last (?:words?|part|thing)|ending|end|last)) (?:of|for|on|in) {_W}",
    rf"(?:make|have|let) (?:the |their )?{_NAME} (?:(?P<e2>end)|(?P<f2>start|begin)) (?:with|in) {_X} (?:for|on|of) {_W}",
    rf"(?:(?P<e2>end|finish)|(?P<f2>start|begin)) (?:the |their )?{_NAME} (?:with|in) {_X} (?:for|on|of) {_W}",
    # add December 22 to the end (of these files' names)
    rf"{_ADDS} {_X} {_place(1)}(?: (?:of|for|on|in|to) {_W})?",
    # add December 22 after / before the name of these files
    rf"{_ADDS} {_X} (?:to|on|onto|in|into) {_W},? {_place(1)}(?: {_THEIR})?",
    # these files need December 22 at the end
    rf"(?P<what>(?:these|those|this|that|the|my) .+?) (?:needs?|should (?:have|say|get)|must have|(?:has|have) to have|gets?|wants?) {_X} {_place(1)}(?: {_THEIR})?",
    # add the suffix Final to these files; suffix these files with Final
    rf"{_ADDS} (?:the |a )?(?:(?P<e2>suffix)|(?P<f2>prefix)) (?:of |saying )?{_X} (?:to|on|onto|for) {_W}",
    rf"(?:(?P<e2>suffix)|(?P<f2>prefix|prepend)) {_W} with {_X}",
    rf"(?:(?P<e2>append|tack)|(?P<f2>prepend)) {_X} (?:on )?(?:to|onto) {_W}",
    # the end of these should say December 22; make the end of those include it
    rf"(?:(?:make|have|let|set|change|edit|update|get) )?(?:the |their )?(?:(?P<e2>{_END})|(?P<f2>{_FRONT})) (?:of|for|on) {_W} (?:(?:should|must|has to|have to|needs? to|to) )?(?:now |also |just )?(?:include|say|be|read|have|contain|says|is|reads|to) {_X}",
    # (I want) these to end with December 22; end those with December 22
    rf"{_THESE}(?: names?)? (?:to |should |must |need to |have to |has to )?(?:(?P<e2>end|finish)|(?P<f2>start|begin)) with {_X}",
    rf"(?:(?P<e2>end|finish)|(?P<f2>start|begin|lead))(?: off)? {_W} (?:with|by) {_X}",
    # (I want) December 22 (added) at the end of these
    rf"(?:make |have |let )?(?!{_ADDS}\b)(?!adding|putting){_X}(?: (?:added|put|placed|appended|attached|stuck|tacked on|inserted|included|written|goes|go|to go|to be|is|be|should be|should go|needs? to (?:be|go)|must be)){{0,2}} {_place(1)} (?:of|for|on) {_W}(?: added| put)?",
]
_READ = [re.compile(form, re.I) for form in _FORMS]


def asked(text: str) -> Added | None:
    """Words that are to be added to names; None when it is not clearly that."""
    if len(text) > 240 or not re.search(rf"\b(?:{_END}|{_FRONT}|ends?|starts?|begins?|after|before|append|prepend|ahead)\b", text, re.I):
        return None
    said = _clean(text)
    renames = re.match(r"(?:re-?name)\b", said, re.I) is not None
    for form in _READ:
        m = form.fullmatch(said)
        if m is None:
            continue
        g = m.groupdict()
        words, whose = _named(re.sub(r"^(?:adding|putting|having|using|i want|i need|have|with) ", "", g["words"], flags=re.I)), _whose(g.get("what") or "")
        if words is None or whose is None:
            continue
        rest = said.replace(g["words"], " ", 1)
        names = re.search(rf"\b{_NAME}\b", rest, re.I) is not None
        if _ELSE.search(rest) and not renames and not names:
            return None
        what, count = whose
        if re.search(rf"\b(?:{_END}|{_FRONT}|and then|then)\b", what, re.I) or len(what.split()) > 9:
            continue
        # "Add Final to the end of the essay" may be about its text: a name, or files that are pointed at, have to be said.
        pointed = bool(g.get("what")) and (not what or re.match(r"(?:these|those) |this (?:file|pdf|folder|photo|picture|video|document)\b", f"{what} ", re.I) is not None)
        if not (renames or names or pointed):
            return None
        end = any(g.get(k) for k in g if k[0] == "e")
        return Added(what, words, end, count)
    return None


def added(stem: str, words: str, end: bool) -> str:
    """ "Essay" and "Final": "Essay - Final". As Finder does it, a / in a name is a : on the disk."""
    words = words.replace("/", ":")
    if (stem.lower().endswith if end else stem.lower().startswith)(words.lower()):
        return stem  # it is there already
    joint = "" if re.match(r"[-_ .(]" if end else r".*[-_ .)]$", words) else " - "
    return f"{stem}{joint}{words}" if end else f"{words}{joint}{stem}"
