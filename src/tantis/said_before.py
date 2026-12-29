""" "Open a website with the matte box you recommended": which one that is stands in what Tantis said before.

28 December, the owner: after "The Corvo Frame! is a good choice for a small matte box", the request "open a website with the
corvo frame map box you provided" (the names here are made up) was searched for as it stands, "you provided" included. No model is asked: the words are looked for
in the last answers, and the name that is found takes their place before any other rule reads the request.

  points(text)            where a request points to something that Tantis said, or None
  resolve(text, earlier)  Meant: the request with the name in it. Which: it cannot be told, so the user is asked.
                          None: nothing here points to an answer, or not at a thing that has a name ("the file you found")
  heard(text, last)       a word that speech wrote down wrong, put right from the last answer: "mat box", after one on matte boxes,
                          and "Uvane Automatic", after the Juvane Automatic
  chosen(which, text)     the request with the name that the user gives after the question
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .heard_names import _COMMON, alike, sound
from .plain_words import ordinary

POINTS_S = 30 * 60  # how long "the one you recommended" can be about an answer
HEARD_S = 10 * 60  # so long the last answer may put a word right
NAME_NEAR = 0.75  # how alike a name has to sound: "Uvane" and "Juvane" are 0.84
ASK_S = 180.0
MOST_NAMES = 4  # in a question which one is meant


@dataclass(frozen=True)
class Said:
    """An answer that the user got."""

    question: str
    answer: str
    pages: tuple[tuple[str, str], ...] = ()  # (title, address) of what it was read from


@dataclass(frozen=True)
class Meant:
    text: str
    name: str
    pages: tuple[tuple[str, str], ...] = ()
    names: tuple[str, ...] = ()  # for a page about each of these


@dataclass(frozen=True)
class Which:
    before: str  # the request around the name that is missing
    after: str
    names: tuple[str, ...] = ()  # none: nothing to choose from
    kind: str = ""  # "camera"
    pages: tuple[tuple[str, str], ...] = ()
    many: int = 1  # how many are meant: "those two"
    page: bool = False  # a page about it is to be opened

    @property
    def says(self) -> str:
        thing = f"{self.kind} " if self.kind else ""
        if self.many > 1:
            thing = f"{_NUMBER.get(self.many, '')} {self.kind or 'ones'} ".lstrip()
            if not self.names:
                return f"I cannot tell which {thing}you mean. What are they called?"
        if self.names:
            few = self.names[0] if len(self.names) == 1 else ", ".join(self.names[:-1]) + " or " + self.names[-1]
            return f"Which {thing or 'one '}do you mean: {few}?"
        return f"I cannot tell which {thing or 'one '}you mean. What is it called?"


# ------------------------------------------------------------------ the words that point
_DID = (
    r"(?:(?:just|already|also|kindly|once|originally|previously|initially)\s+)?(?:provided|gave|given|told|mentioned|recommended|suggested|listed|named|said|found|showed|shown|talked\s+about|(?:were\s+)?talking\s+about"
    r"|spoke\s+(?:of|about)|came\s+up\s+with|brought\s+up|picked(?:\s+out)?|chose|described|proposed|offered|advised|pointed\s+(?:out|to)|referred\s+to|answered(?:\s+with)?)"
)
_POINTS = re.compile(
    rf"[\s,]+(?:(?:that|which)\s+)?you(?:['\u2019]ve|\s+have|\s+had)?\s+{_DID}"
    r"(?:\s+(?:to\s+)?(?:me|us))?(?:\s+(?:about|of))?"
    r"(?:\s+(?:just\s+now|before|earlier(?:\s+today)?|above|today|already|first|last(?:\s+time)?|a\s+(?:minute|moment|second|while|bit)\s+ago|yesterday(?:\s+(?:morning|afternoon|evening))?|this\s+(?:morning|afternoon|evening)|last\s+night|the\s+other\s+day|recently|(?:in|with)\s+(?:your|the|that)\s+(?:(?:last|previous)\s+)?(?:answer|response|reply|message|list)))*"
    # Then the phrase is over. Not "the gifts you gave your mother", "the way you said to open it", nor a title: "the things you
    # said by ...", "what you said lyrics".
    r"(?=\s*(?:$|[.,;:!?)]|(?:please|thanks|for me|in|on|and|or|is|are|was|were|cost|costs|has|have|does|do|did|will|can|could|work|works|so|then|with|vs|versus|compared|right|now|again|instead|online|from|at|that|which|look|looks|sell|sells|come|comes|weigh|weighs|last|lasts|still|better|worth|really|actually|if|when|because|since|but|for|open|opens|close|closes|fit|fits|need|needs|use|uses|any\s+good|good|bad|expensive|cheap|available|online)\b))"
    r"|\s+(?:from|in)\s+your\s+(?:(?:last|previous|earlier)\s+)?(?:answer|response|reply|list|recommendations?|suggestions?)(?=\W|$)",
    re.I,
)
# A phrase begins after one of these.
_THE = frozenset("the that this those these a an any some your my which whatever whichever".split())
_EDGE = frozenset(
    "about on with for regarding covering concerning to up open opens opening find finds show shows me us google search buy order is are was were does do did how much many cost costs called named see get gets give"
    " play watch visit and or into in at by from like look check read tell what everything anything all bring pull go take if when why who where compare between versus vs of".split()
)
# What Tantis wrote itself, and things of the Mac: these go on as before, with the earlier tasks in the model's prompt. Not in a
# search, except for what is on the Mac: "look up the video you mentioned" would be searched for as it stands.
_OWN = re.compile(
    r"(?:summ[ae]r(?:y|ies)|recaps?|overviews?|answers?|responses?|repl(?:y|ies)|explanations?|breakdown|steps?|instructions?|text|paragraphs?|lists?|translations?|poems?|stor(?:y|ies)|essays?|code|comparison|definition|formula|solution|directions|notes?"
    r"|files?|folders?|documents?|docs?|windows?|tabs?|apps?|buttons?|menus?|settings?|e-?mails?|messages?|photos?|pictures?|images?|screenshots?|downloads?|links?|websites?|sites?|pages?|web|articles?|sources?|videos?|vids?|clips?|results?|appointments?|events?|reminders?|timers?)",
    re.I,
)
_ON_MAC = re.compile(
    r"(?:files?|folders?|documents?|docs?|windows?|tabs?|apps?|buttons?|menus?|settings?|e-?mails?|messages?|notes?|photos?|pictures?|images?|screenshots?|downloads?|appointments?|events?|reminders?|timers?)", re.I
)
_SEARCHES = re.compile(
    r"\b(?:look(?:ing)?\s+up|look-?up|look(?:ing)?\s+for|search(?:ing)?|google|research)\b|\b(?:website|site|page|article|video|report|outline|review|paper)s?\s+(?:about|on|with|for|covering)\s*$", re.I
)
_ANY = frozenset("one ones thing things stuff product products option options item items choice choices pick picks suggestion suggestions recommendation recommendations name names brand brands model models kind type".split())
_NTH = {w: i for i, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth".split())} | {f"{i + 1}{e}": i for i, e in enumerate("st nd rd th th th th th th th".split())} | {"last": -1, "top": 0, "final": -1}
_PLAIN = frozenset(
    "good best better great nice cheap cheaper cheapest expensive budget affordable new newest latest old older small smaller big bigger cool same other exact specific particular whole little fancy decent popular recommended suggested first-mentioned".split()
)
_SAYS_LITTLE = frozenset("good best better great nice cool new newest latest same other exact specific particular whole popular recommended suggested first-mentioned".split())
_SMALL = frozenset(
    "the a an of and or to in on for with is are was were be been it its this that these those you i me my your we us our he she they them his her their as at by from not no so if but than then can could will would do does did has have had"
    " what which who how why when where one more most very just also there here about into over up out".split()
)
# Words that are typed or sent as they are said, or that something else reads.
_LITERAL = re.compile(
    r"^\W*(?:(?:hey|ok|okay|so|and|then|now|please|tantis|can you|could you|would you|will you|just|i want you to|i want to)[\s,]+)*(?:type|write(?!\s+(?:me\s+)?(?:up\s+)?(?:a|an|the)\s+(?:\w+\s+){0,3}(?:about|on|of)\b)|dictate|paste|send|text|message|e-?mail|tell|reply|respond|post|comment|share|remind|say|repeat|draft|call"
    r"|(?:put|save|add|copy|insert|note|jot|move)\b.*\b(?:notes?|document|doc|word|pages|clipboard|page|file|folder|calendar|reminders?))\b",
    re.I,
)
# Open, find, search and questions: what would go to a search engine with the words as they stand.
_WEB = re.compile(
    r"\b(?:open|pull up|bring up|find|search|look(?:ing)? (?:up|for|at)|look-?up|google|show|get|go to|take me to|buy|order|visit|play|watch|check|read|website|web page|article|price|cost|costs|much|how|what|what's|who|who's|where|where's|when|why|which|is|are|does|do|did|was|can|will|tell me|compare|research|report|summary|outline|review|paper|more)\b",
    re.I,
)


@dataclass(frozen=True)
class Pointed:
    start: int  # of what is replaced: "the corvo frame map box you provided"
    end: int
    words: tuple[str, ...]  # without "the" and "you provided"
    many: bool = False  # "those you listed"
    begins: tuple[int, ...] = ()  # where each word stands


def _tokens(text: str) -> list[re.Match]:
    return list(re.finditer(r"[^\W_]+(?:[\u2010\u2011'\u2019.\u00d7\u2033/-][^\W_]+)*[+\u2033]?", text))


def points(text: str) -> Pointed | None:
    """The part of a request that means something Tantis said."""
    for m in _POINTS.finditer(text):
        words: list[re.Match] = []
        start = m.start()
        for w in reversed(_tokens(text[: m.start()])):
            low = w[0].lower()
            if re.search(r"[,;:]\s*$", text[w.end() : words[-1].start() if words else m.start()].rstrip() + " ") and words:
                break
            if low in _THE or low in ("what", "everything", "anything", "all") and not words:
                start = w.start()
                break
            if low in _EDGE or len(words) == 8:
                break
            words.append(w)
            start = w.start()
        words.reverse()
        if not words and start == m.start():
            continue  # "you said" after a verb: "is that what you ... "
        last = words[-1][0].lower() if words else ""
        return Pointed(start, m.end(), tuple(w[0] for w in words), last in ("ones", "things", "options") or last.endswith("s") and not last.endswith("ss"), tuple(w.start() for w in words))
    return None


# ------------------------------------------------------------------ the names in an answer
_NO_NAME = frozenset(
    "it this that these those other others another both each every all some many most more few several you i we they he she if when while for in on at as to its their your his her our there here yes no not and or but so because since with without from by"
    " after before during under over about also however first second third next then finally overall note tip the a an what which who how why where is are was were be do does did can could will would should may might must have has had"
    " monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september october november december today tomorrow yesterday am pm usd ok sources source according additionally additional features feature"
    " pros cons price prices cost ideal great good best designed available known compared unlike like using use".split()
)
_INSIDE = frozenset("of the de la le du von van der for y &".split())


def _clean(name: str) -> str:
    return " ".join(re.sub(r"[!?\u201c\u201d\"*`]+", " ", name).split()).strip(" ,;:.-\u2013\u2014'")


def _is_name(word: str) -> bool:
    tail = re.search(r"[-\u2010\u2011]([^\W_]+)$", word)
    if tail and tail[1][:1].islower():
        return False  # "studio-approved"
    return word[:1].isupper() or bool(re.search(r"\d", word) and re.search(r"[^\W\d_]|[\u00d7\u2033]", word)) or bool(re.search(r"[a-z][A-Z]", word))


def _runs(line: str, known: set[str]) -> list[str]:
    """The names in one line, from left to right; not those that the question had already."""
    out, now, last = [], [], None
    toks = _tokens(line)
    known = known | {"am", "pm"}

    def close():
        while now and now[-1][0].lower() in _INSIDE:
            now.pop()
        while now and now[0][0].lower() in _NO_NAME:
            now.pop(0)
        if now:
            words = [w[0] for w in now]
            starts = not line[: now[0].start()].strip(" *-\u2022\"\u201c") or bool(re.search(r"[.!?:]\s+[\"\u201c]?$", line[: now[0].start()]))
            alone = len(words) == 1
            after = re.match(r"[!\"\u201d]?\s*(?:,|\(|is\b|was\b|are\b|has\b|offers\b|costs\b|by\b|\u2013|\u2014|:|$)", line[now[-1].end() :])
            if not (alone and starts and not after and not re.search(r"\d|[a-z][A-Z]", words[0])) and not all(re.fullmatch(r"[\d.,/%]+", w) for w in words) and not {re.sub(r"[\u2019']s$", "", w.lower()) for w in words} <= known:
                out.append(_clean(line[now[0].start() : now[-1].end()]))
        now.clear()

    for w in toks:
        gap = line[last.end() : w.start()] if last is not None else ""
        if now and re.search(r"[,;:.()\u2013\u2014|/?]|\s-\s", gap) or now and re.search(r"[!\"\u201d]", gap) and not _is_name(w[0]):
            close()
        if _is_name(w[0]) or now and w[0].lower() in _INSIDE or now and re.fullmatch(r"\d{1,4}", w[0]) or now and w[0] in ("II", "III", "IV"):
            now.append(w)
        elif now:
            close()
        last = w
    close()
    return [n for n in out if len(n) > 1]


def _heads(answer: str) -> list[str]:
    """What the points of a list are about: "1. Halden AirPot 9: ...", "- **Blue Fern** (Main Street)"."""
    out = []
    for line in answer.splitlines():
        if not (m := re.match(r"\s*(?:[-*\u2022]|\d{1,2}[.)])\s+(.+)", line)):
            continue
        body = m[1]
        head = _clean(re.split(r"\s*(?::|\s[-\u2013\u2014]\s|\(|,|\s(?:is|are|was|has|offers|costs)\s)", body.replace("**", ""))[0])
        words = head.split()
        if 1 <= len(words) <= 8 and words[0].lower() not in _NO_NAME and _is_name(words[0]):
            out.append(head)
    return out


def names_in(said: Said) -> list[str]:
    """The names that an answer gives, the points of a list first; not those that the question had."""
    known = {w[0].lower() for w in _tokens(said.question)}
    text = said.answer.replace("**", "")
    heads = _heads(text)
    out = heads if len(heads) > 1 else []
    for line in text.splitlines():
        out += _runs(re.sub(r"^\s*(?:[-*\u2022]|\d{1,2}[.)])\s+", "", line), known)
    seen: dict[str, str] = {}
    for n in out:
        key = _flat(n)
        if not any(key in k for k in seen):  # "AirPot 9" after "Halden AirPot 9"
            seen[key] = n
    return list(seen.values())


def _main(said: Said) -> str:
    """The one that the answer comes down to: "The best one is the Halden AirPot 9", "Blue Fern is a good choice"."""
    lines = said.answer.replace("**", "").strip().splitlines()
    if not lines or re.match(r"\s*(?:[-*\u2022]|\d{1,2}[.)])\s", lines[0]):
        return ""
    lead = re.split(r"(?<=[.!?])\s+(?=[A-Z][a-z])", lines[0])[0]
    if not re.search(r"\b(?:is|are|was|has|offers|recommend|suggest|try|costs)\b", lead):
        lead = lines[0]  # "Frame!" ended no sentence
    names = _runs(lead, {w[0].lower() for w in _tokens(said.question)})
    if len(names) == 1:
        return names[0]
    flat = " ".join(re.sub(r"[!?\u201c\u201d\"]", " ", lead).split())
    first = [n for n in names if re.search(rf"\b(?:is|was|called|recommend|suggest|try)\s+(?:the\s+|a\s+|an\s+)?{re.escape(n)}(?!\s*(?:and|or)\s)(?!\w)", flat, re.I)]
    begins = [n for n in names if re.match(rf"(?:the\s+)?{re.escape(n)}\s+(?:is|was|has|offers|costs)\b", flat, re.I)]
    return (begins or first or [""])[0] if len(begins or first) == 1 else ""


# ------------------------------------------------------------------ alike
def _flat(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.lower())


def _stem(word: str) -> str:
    low = _flat(word)
    if re.search(r"(?:x|ch|sh|ss|z)es$", low):
        return low[:-2]
    return low[:-1] if len(low) > 3 and low.endswith("s") and not low.endswith("ss") else low


def _spelled(word: str) -> str:
    """Two spellings of one sound, strictly: "mat" and "matte", "Canon" and "cannon"; not "bread" and "breed"."""
    low = _flat(word)
    low = re.sub(r"([bdfgklmnprst])\1e$", r"\1", low)
    return re.sub(r"([bdfgklmnprst])\1", r"\1", low.replace("ph", "f").replace("ck", "k"))


def _short(word: str) -> str:
    return re.sub(r"([bdfgklmnprst])\1e$", r"\1", _flat(word))  # "matte" has the vowel of "mat"


def _near(a: str, b: str) -> float:
    if _stem(a) == _stem(b):
        return 1.0
    if re.search(r"\d", a + b):
        return 0.0
    return alike(_short(a), _short(b))


def _content(word: str) -> bool:
    return len(word) >= 3 and word.lower() not in _SMALL


def _mended(words: list[str], said: Said) -> list[str]:
    """Each word as the answer has it, when a word there sounds like it and stands beside the same other word."""
    there = [w[0] for w in _tokens(said.answer)]
    asked = {_stem(w[0]) for w in _tokens(said.question)}
    out = []
    for i, w in enumerate(words):
        same = [t for t in there if _stem(t) == _stem(w)]
        found, score = "", 0.0
        for j, t in enumerate(there):
            if _stem(t) == _stem(w) or not _content(t) or not _content(w) or sound(t)[:1] != sound(w)[:1]:
                continue
            beside = i + 1 < len(words) and j + 1 < len(there) and _content(words[i + 1]) and _stem(there[j + 1]) == _stem(words[i + 1])
            beside = beside or i > 0 and j > 0 and _content(words[i - 1]) and _stem(there[j - 1]) == _stem(words[i - 1])
            if beside and (near := _near(w, t)) >= 0.5 and near > score:
                found, score = t, near
        # What the answer only says after the question was heard wrong there, too.
        out.append(found if found and (not same or _stem(w) in asked) else next((t for t in same if t[:1].isupper()), w) if same else w)
    return out


def _covers(words: list[str], name: str, near: bool = True) -> set[int]:
    """Which of these words are in the name: "air pot 9" is AirPot 9; `near`: what only sounds like it, too."""
    parts, hit = [w for w in name.split() if w.lower() not in _INSIDE], set()
    joined = {_flat("".join(parts[i:j])) for i in range(len(parts)) for j in range(i + 1, min(len(parts), i + 3) + 1)}
    for size in (3, 2, 1):
        for i in range(len(words) - size + 1):
            run = words[i : i + size]
            if not hit & set(range(i, i + size)) and len(_flat("".join(run))) > (0 if size == 1 and run[0].isdigit() else 1) and _flat("".join(run)) in joined:
                hit |= set(range(i, i + size))
    for i, w in enumerate(words):
        if i not in hit and near and _content(w) and any(_near(w, p) >= (0.8 if len(w) > 3 else 0.9) for p in parts if _content(p)):
            hit.add(i)
    return hit


# ------------------------------------------------------------------ what is meant
def _in(word: str, said: Said, near: bool = True) -> bool:
    rows = [w[0] for w in _tokens(f"{said.question}\n{said.answer}")]
    return any(_stem(word) == _stem(r) or near and len(word) > 3 and _content(r) and _near(word, r) >= 0.88 for r in rows)


def _to_choose(said: Said) -> list[str]:
    heads = _heads(said.answer.replace("**", ""))
    return heads if len(heads) > 1 else names_in(said)


def _by_name(p: Pointed, said: Said) -> tuple[str, list[str], list[str]] | None:
    """(the name, the user's words that are not in it, the names to choose from), when the words are part of a name there."""
    asked = {_stem(w[0]) for w in _tokens(said.question)}
    kind = [w for w in p.words if w.lower() not in _ANY and w.lower() not in _PLAIN and w.lower() not in _NTH]
    # The words that tell one from another: not those of the question ("camera"), nor the "box" that all of them are.
    scores = [(len({i for i in _covers(kind, n) if _stem(kind[i]) not in asked}), n) for n in names_in(said)]
    top = max((n for n, _ in scores), default=0)
    best = [name for n, name in scores if n == top]
    if not top:
        return None
    if len(best) > 1:
        return "", kind, best
    hit = _covers(kind, best[0])
    more = [w for i, w in enumerate(kind) if i not in hit]
    if not _covers(kind, best[0], near=False) and not all(_in(w, said) or w not in _mended(kind, said) for w in more):
        return None  # "copper" sounds like "Keeper", but nothing there is a kettle
    return best[0], more, best


def _by_kind(p: Pointed, said: Said, sure: bool = True) -> tuple[str, list[str], list[str]]:
    """The same for "the camera you recommended", "the second one you listed". Not `sure` that this is the answer that is meant:
    then only a number picks one."""
    kind = [w for w in p.words if w.lower() not in _ANY and w.lower() not in _PLAIN and w.lower() not in _NTH]
    nth = next((_NTH[w.lower()] for w in p.words if w.lower() in _NTH), None)
    row, names = _to_choose(said), names_in(said)
    if nth is not None:
        return (row[nth], [], row) if len(row) > 1 and -len(row) <= nth < len(row) else ("", kind, row)
    asked = {_stem(w[0]) for w in _tokens(said.question)}
    tells = [w for w in p.words if w not in kind[-1:] and w.lower() not in _ANY and w.lower() not in _SAYS_LITTLE and _stem(w) not in asked]
    if tells and len(row) > 1:  # "the cheap one", "the full-frame camera": the one whose line says so, when only one does
        lines = [line for line in re.split(r"\n|(?<=[.!?])\s+", said.answer) if all(any(_stem(w) == _stem(t[0]) for t in _tokens(line)) for w in tells)]
        among = {n for line in lines for n in row if n in _clean(line.replace("**", ""))}
        if len(among) == 1:
            return among.pop(), kind, row
    if not sure or p.many and len(row) > 1:
        return "", kind, row
    return (names[0] if len(names) == 1 else _main(said)), kind, row


def _fits(p: Pointed, said: Said, all_of_it: bool = False) -> bool:
    """Whether this answer is about such a thing: "the restaurant you mentioned" is in none about cameras."""
    kind = [w for w in p.words if w.lower() not in _ANY and w.lower() not in _PLAIN and w.lower() not in _NTH]
    if not kind:
        return True
    about = said if all_of_it else Said(said.question, said.answer.strip().split("\n")[0])
    return _in(kind[-1], about) or _mended(kind, about)[-1] != kind[-1]


def _find(p: Pointed, earlier: list[Said]) -> tuple[Said | None, tuple[str, list[str], list[str]]]:
    late = list(reversed(earlier))
    if any(w.lower() in _NTH for w in p.words):  # "the second one" is in an answer that lists several
        late = [said for said in late if len(_to_choose(said)) > 1] or late
    kind = [w for w in p.words if w.lower() not in _ANY and w.lower() not in _PLAIN]
    for said in late:  # a name in its own letters, before one that a later answer has and that only sounds like it
        named = [n for n in names_in(said) if kind and len(_covers(kind, n, near=False)) == len(kind)]
        if len(named) == 1:
            return said, (named[0], [], named)
    tells = [w for w in p.words[:-1] if w.lower() not in _ANY and w.lower() not in _PLAIN and w.lower() not in _NTH]
    for said in late:
        if got := _by_name(p, said):
            return said, got
        # "The Sony camera", and this answer is about cameras without a word of Sony: perhaps the one before it.
        if _fits(p, said) and all(_in(w, said) or w not in _mended(list(p.words), said) for w in tells) and any(got := _by_kind(p, said)):
            return said, got
    for whole in (False, True):
        for said in late:
            if _fits(p, said, whole) and any(got := _by_kind(p, said)):
                return said, got
    for said in late:  # none names such a thing: the last answer with several names in it is asked about
        if len((got := _by_kind(p, said, sure=False))[2]) > 1:
            return said, got
    return None, ("", [], [])


def _written(name: str, more: list[str], said: Said) -> str:
    """The name, and what kind of thing it is where the name alone says little: "Corvo Frame matte box"."""
    more = [w for w in _mended(more, said) if w.lower() not in _ANY and w.lower() not in _PLAIN]
    if len(name.split()) > 2 or not more:
        return name
    return " ".join([name, *more[-2:]])


def resolve(text: str, earlier: list[Said]) -> Meant | Which | None:
    """`earlier`: the answers that are recent enough, oldest first."""
    p = points(text)
    if p is None:
        return _of_these(text, earlier)
    if _LITERAL.match(text) or not _WEB.search(text[: p.start] or text):
        return None
    if p.words and _OWN.fullmatch(p.words[-1]) and (_ON_MAC.fullmatch(p.words[-1]) or not _SEARCHES.search(text[: p.start])):
        return None
    after, start = text[p.end :], p.start
    said, (name, more, names) = _find(p, earlier)
    page = bool(_PAGE.search(text) and _OPENS.search(text))
    if not name and p.many and said is not None:  # "the watches you recommended"
        count = next((_COUNT[w.lower()] for w in p.words if w.lower() in _COUNT), 2 if "both" in text[:start].lower().split()[-2:] else 0)
        if 2 <= len(names) <= MOST_NAMES and count in (0, len(names)):
            start = re.search(r"(?:\b(?:both|all|each)(?: of)? )?$", text[:start], re.I).start()
            return Meant(_put(text[:start], _all(names), after), _all(names), said.pages, tuple(names) if page else ())
    if not name:
        if re.search(r"\bnotes?\b", after, re.I):
            return None  # "... and put it into a note": the model has the earlier tasks for that
        kind = " ".join(w for w in p.words[-2:] if w.lower() not in _ANY and w.lower() not in _PLAIN and w.lower() not in _NTH).lower()
        return Which(text[:start], after, tuple(names[:MOST_NAMES]), kind, said.pages if said else (), page=page)
    full = _written(name, more, said)
    # "The Lord of the Rings you mentioned": what stands before the last "the" is in the name, too.
    parts, ahead = [w.lower() for w in name.split()], _tokens(text[:start])
    while ahead and ahead[-1][0].lower() in parts and (ahead[-1][0].lower() not in _SMALL or len(ahead) > 1 and ahead[-2][0].lower() in parts):
        start = ahead.pop().start()
    the = "the " if full != name and text[start:].lower().startswith("the ") else ""
    return Meant(_put(f"{text[:start]}{the}", full, after), full, said.pages)


# ------------------------------------------------------------------ "those two watches", without "you said"
_COUNT = {"two": 2, "three": 3, "four": 4, "2": 2, "3": 3, "4": 4}
_NUMBER = {2: "two", 3: "three", 4: "four"}
_PAGE = re.compile(r"\b(?:web ?sites?|web ?pages?|pages?|sites?|articles?)\b", re.I)
_OPENS = re.compile(r"\b(?:open|pull up|bring up|find|show|get|load|go to|take me to|give me|look (?:up|for)|search|visit|see|want|need|launch|browse)\b", re.I)
_TO_THEM = re.compile(r"\b(?:(?:web ?site|web ?page|page|site|article)s?\s+(?:\w+\s+)?(?:about|on|with|for|of|covering|showing|that\s+(?:has|shows|covers))|look(?:ing)?\s+up|search(?:\s+(?:google|the\s+web|online))?\s+for|google|research)\s+(?=\S)", re.I)
_SHOWS = re.compile(r"\b(?:show me|open(?: up)?|pull up|bring up|find(?: me)?)\s+(?=.+\bon (?:a|the|some) (?:web ?site|web ?page|page|site)$)", re.I)
_AFTER_THEM = re.compile(r"(?:[\s,]+(?:please|too|for me|now|thanks|thank you|online|on (?:a|the|some) (?:web ?site|web ?page|page|site)|in (?:a|the) new tab|in (?:zen|safari|chrome|my browser)))*[\s.!?]*$", re.I)
_THESE = re.compile(
    r"(?:(?P<each>both|each(?: one)?|every one|all)\b(?:\s+of\b)?\s*)?(?:(?P<det>those|these|them|the|that|this|it)\b\s*)?(?:(?P<nth>first|second|third|fourth|last|other)\b\s*)?(?:(?P<n>two|three|four|2|3|4)\b\s*)?(?P<noun>[\w'-]+(?:\s+[\w'-]+){0,2})?", re.I
)
_TIME = re.compile(r"(?:days?|times?|years?|weeks?|months?|kinds?|types?|sorts?|ways?)", re.I)


def _all(names) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _put(before: str, name: str, after: str) -> str:
    return " ".join(f"{before}{name}{after}".split())


def _of_these(text: str, earlier: list[Said]) -> Meant | Which | None:
    """ "Open a website with those two watches", "a page for each of them", "look up the second one". Only in a search or for a page:
    everything else goes on as before. What may be on the screen ("those two tabs"), and what is a topic as it stands ("both
    world wars"), is left alone."""
    lead = next((m for m in (*_TO_THEM.finditer(text), *_SHOWS.finditer(text))), None)
    if lead is None or _LITERAL.match(text):
        return None
    tail = _AFTER_THEM.search(text)
    m = _THESE.fullmatch(text[lead.end() : tail.start()].strip())
    if m is None or not any(m[k] for k in ("each", "det", "nth")):
        return None
    each, det, noun, nth = (m["each"] or "").lower(), (m["det"] or "").lower(), m["noun"] or "", (m["nth"] or "").lower()
    words = noun.split()
    if words and (_OWN.fullmatch(words[-1]) or _TIME.fullmatch(words[-1]) or any(w.lower() in _SMALL and w.lower() not in _ANY for w in words)):
        return None
    if det in ("the", "") and not (nth or m["n"] or each):
        return None
    one = nth not in ("", "other") and not m["n"] or not each and not m["n"] and det in ("that", "this", "it")
    count = 1 if one else _COUNT.get((m["n"] or "").lower(), 2 if each == "both" else 0)
    kind = [w for w in words if w.lower() not in _ANY]
    page = bool(_PAGE.search(text))
    before, after = text[: lead.end()], text[tail.start() :]
    p = Pointed(0, 0, tuple(words))
    fitting = [said for said in reversed(earlier) if not kind or _fits(p, said, True)] if kind else list(reversed(earlier))[:1]
    for said in fitting:
        names = _to_choose(said)
        if one:
            at = _NTH.get(nth)
            if at is not None and not -len(names) <= at < len(names) or at is not None and len(names) < 2:
                continue
            name = names[at] if at is not None else names[0] if len(names) == 1 else _main(said)
            if name:
                return Meant(_put(before, name, after), name, said.pages, (name,) if page else ())
            if len(names) > 1:
                return Which(before, after, tuple(names[:MOST_NAMES]), " ".join(kind).lower(), said.pages, page=page)
        elif 2 <= len(names) <= MOST_NAMES and count in (0, len(names)):
            return Meant(_put(before, _all(names), after), _all(names), said.pages, tuple(names) if page else ())
        elif len(names) > max(count, 1):
            return Which(before, after, tuple(names[: 2 * MOST_NAMES]), " ".join(kind).lower(), said.pages, max(2, count), page)
    if len(kind) > 1 and not m["n"] and not each:
        return None  # "that new lens camera" says itself what it is
    # "The first world war", "both hemispheres", "this song": words to search for, or something on the screen.
    if det not in ("those", "these", "them") and (kind or det in ("this", "it")) and not (det == "that" and kind):
        return None
    return Which(before, after, (), " ".join(kind).lower(), (), 1 if one else max(2, count), page)


def points_here(text: str) -> bool:
    """ "Those two watches" is nothing to search for, whether it is known what they are or not."""
    return isinstance(_of_these(text, []), Which)


def _same_name(heard_: str, there: str) -> bool:
    """ "Uvane" for the Juvane of the answer: both written as names, neither of them a word of English or a common first name."""
    if not (heard_[:1].isupper() and there[:1].isupper()) or min(len(heard_), len(there)) < 4 or {heard_.lower(), there.lower()} & _COMMON:
        return False
    return not ordinary(heard_) and not ordinary(there) and alike(heard_, there) >= NAME_NEAR


def heard(text: str, last: Said | None, names: bool = False) -> str:
    """The request, with a word put right that the last answer spells another way beside the same neighbour. Nothing else is
    changed: both have to sound the same to the letter, and the word as it was heard may not stand in the answer itself. For a
    name it is enough to be close. `names`: only those, from an answer before the last one."""
    if last is None or _LITERAL.match(text) or re.search(r"[\"\u201c]", text):
        return text
    toks, there = _tokens(text), [w[0] for w in _tokens(last.answer)]
    have, out, at = {_stem(t) for t in there}, "", 0
    for i, w in enumerate(toks):
        if not _content(w[0]) or _stem(w[0]) in have or re.search(r"\d", w[0]):
            continue
        sides = [(d, toks[i + d][0]) for d in (1, -1) if 0 <= i + d < len(toks) and _content(toks[i + d][0])]
        for j, t in enumerate(there):
            if not _content(t) or re.search(r"\d", t) or not (_same_name(w[0], t) or not names and _spelled(t) == _spelled(w[0])):
                continue
            if beside := next(((n, there[j + d]) for d, n in sides if 0 <= j + d < len(there) and _stem(there[j + d]) == _stem(n)), None):
                # "Matte Box" in a title is "matte box" here; in "Canon camera" the capital is the name's own.
                title = t[1:].islower() and beside[0].islower() and beside[1][:1].isupper()
                out, at = out + text[at : w.start()] + (t.lower() if title else t), w.end()
                break
    return out + text[at:]


def chosen(which: Which, text: str) -> Meant | None:
    """The answer to "Which one do you mean?"; None when it is something else."""
    said = re.sub(r"^\W*(?:(?:no|yes|yeah|i mean|i meant|it's|it is|the name is|it's called|it is called|um+|uh+|oh)[\s,]+)*", "", " ".join(text.replace("\u2019", "'").split()), flags=re.I).strip(" .!?,")
    said = re.sub(r"[\s,]+(?:please|thanks|thank you)$", "", said, flags=re.I)
    words = [w[0] for w in _tokens(said)]
    if which.many > 1 and which.names:
        some = _some(which, said)
        return Meant(_put(which.before, _all(some), which.after), _all(some), which.pages, tuple(some) if which.page else ()) if some else None
    if not 1 <= len(words) <= 8:
        return None
    name = ""
    rest = [w for w in words if w.lower() not in _THE and w.lower() not in _ANY and w.lower() != "please"]
    if len(rest) == 1 and (nth := _NTH.get(rest[0].lower())) is not None:
        name = which.names[nth] if -len(which.names) <= nth < len(which.names) else ""
    elif not rest and len(which.names) == 1 or len(which.names) == 1 and re.fullmatch(r"(?:yes|yeah|yep|yup|sure|right|correct|that one|exactly)[\s.!]*", text.strip(), re.I):
        name = which.names[0]
    elif rest:
        scores = [(len(_covers(rest, n)), n) for n in which.names]
        top = max((s for s, _ in scores), default=0)
        best = [n for s, n in scores if s == top]
        if top == len(rest) and len(best) == 1:
            name = best[0]
        elif not which.names and re.match(r"(?!.*\b(?:open|find|search|show|play|stop|cancel|never ?mind|what|how|why|can|could|do|is)\b)", said, re.I):
            name = said  # "What is it called?" "Corvo Frame"
    if not name:
        return None
    return Meant(_put(which.before, name, which.after), name, which.pages, (name,) if which.page else ())


def _some(which: Which, said: str) -> list[str]:
    """ "The first two", "all of them", "the Juvane and the Seamaro"."""
    names = list(which.names)
    if re.fullmatch(r"(?:all|every one|each)(?: of (?:them|those|these))?|all (?:three|four)(?: of them)?", said, re.I):
        return names[:MOST_NAMES]
    if m := re.fullmatch(r"(?:the )?(first|last) (two|three|2|3)(?: ones)?", said, re.I):
        n = _COUNT[m[2].lower()]
        return names[:n] if m[1].lower() == "first" else names[-n:]
    out = []
    for part in re.split(r"\s*(?:,|\band\b|&)\s*", said):
        if part and (got := chosen(Which("", "", which.names), part)) is not None and got.name not in out:
            out.append(got.name)
        elif part:
            return []
    return out
