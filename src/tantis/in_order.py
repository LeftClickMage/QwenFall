"""Answers to a numbered list of questions: "1. Eastern 2. No", "the first one is Sam, the second one yes",
"no, no, none, student, yes", "no to the first two and yes to the last one".

24 December: an application showed its open questions with numbers, and only answers that named their question were read."""

from __future__ import annotations

import re

_ORDER = "first second third fourth fifth sixth seventh eighth ninth tenth".split()
_COUNT = "one two three four five six seven eight nine ten".split()
_LEAD = r"(?:(?:and|then|also|so|for|the|question|number|answer|no\.|um|uh|okay|ok|well|is|my|#)[\s,]*)*"
_MARK = re.compile(
    rf"(?:^|(?<=[\s,;.]))#?(?:(?P<d>\d{{1,2}})(?P<p>\s*[.):\u2013-]|\s+is\b)?"
    rf"|(?P<o>{'|'.join(_ORDER)}|last)(?P<ow>\s+(?:one|question|answer))?(?P<oi>\s*(?:is|:|,|-|should be|put))?"
    rf"|(?P<c>{'|'.join(_COUNT)})(?P<ci>\s*(?:is\b|:|-))?)(?=\s|$)", re.I)  # fmt: skip
_ALL = re.compile(
    rf"\W*(?:and |but |then )?(?P<v>yes|yeah|no|nope|none|n/?a)(?:,)? (?:to|for|on) (?:the )?"
    rf"(?:(?P<all>all(?: of)?(?: them| those| these)?(?: questions)?|both(?: of)?(?: them| those)?|every(?:thing|one| one| question)|each(?: one| of them)?)"
    rf"|(?P<rest>(?:all )?(?:the )?(?:rest|others?|other ones|remaining(?: ones)?)(?: of them)?)"
    rf"|(?P<end>first|last) (?P<n>{'|'.join(_COUNT)}|\d)(?: ones| questions)?"
    rf"|(?:number |question )?(?P<one>{'|'.join(_ORDER)}|last|\d{{1,2}})(?: one| question)?)\W*", re.I)  # fmt: skip


def _split(text: str) -> list[str]:
    return [p for p in (re.sub(r"^\W*(?:(?:and|then|also|um|uh)\s+)*|[\s.,;!]+$", "", x, flags=re.I) for x in re.split(r"[,;\n]|\s+and\s+|\s+then\s+|\.\s+", text)) if p]


def _pieces(text: str, many: int) -> dict[int, str]:
    """{place: words} of "1. Eastern 2. No". Bare numbers count only one after the other from 1: "2 years" is no mark."""
    marks: list[tuple[int, int, int, bool]] = []  # place, where it begins, where its answer begins, whether it is surely a mark
    for m in _MARK.finditer(text):
        lead = re.search(rf"(?:^|(?<=[\s,;.])){_LEAD}$", text[: m.start()], re.I)
        begin = lead.start() if lead else m.start()
        if marks and text[marks[-1][2] : m.start()].strip(" ,.;:") and not text[marks[-1][2] : begin].strip(" ,.;:"):
            begin = m.start()  # "3. No. 4. Yes": that No is an answer, and not the "no." of a number
        if m["d"]:
            n, sure = int(m["d"]), bool(m["p"])
        elif m["o"]:
            n, sure = (many if m["o"].lower() == "last" else _ORDER.index(m["o"].lower()) + 1), bool(m["ow"] or m["oi"])
            if not sure:
                continue  # "my first job"
        else:
            n, sure = _COUNT.index(m["c"].lower()) + 1, bool(m["ci"])
        last = marks[-1] if marks else None
        if last and not text[last[2] : begin].strip(" ,.;:"):
            continue  # "2. 3 years": the answer itself
        if not 1 <= n <= many or n <= (last[0] if last else 0) or not sure and n != (last[0] if last else 0) + 1:
            continue
        if not marks and text[:begin].strip(" ,.;:"):
            return {}
        marks.append((n, begin, m.end(), sure))
    if not marks or len(marks) == 1 and not marks[0][3]:
        return {}
    ends = [m[1] for m in marks[1:]] + [len(text)]
    return {n: words for (n, _, start, _), end in zip(marks, ends, strict=True) if (words := text[start:end].strip(" ,;:.!"))}


def _sets(text: str, many: int) -> dict[int, str]:
    """ "No to the first two and yes to the last one": the places and their answers; {} when anything else is said."""
    out: dict[int, str] = {}
    at, rest = 0, ""
    while at < len(text):
        m = _ALL.match(text, at)
        if m is None:
            return {}
        v = "Yes" if m["v"].lower().startswith("y") else "No"
        if m["all"]:
            places = range(1, many + 1)
        elif m["rest"]:
            rest, places = v, range(0)
        elif m["end"]:
            n = int(m["n"]) if m["n"].isdigit() else _COUNT.index(m["n"].lower()) + 1
            places = range(1, n + 1) if m["end"].lower() == "first" else range(many - n + 1, many + 1)
        else:
            w = m["one"].lower()
            places = [int(w) if w.isdigit() else many if w == "last" else _ORDER.index(w) + 1]
        if any(not 1 <= p <= many for p in places):
            return {}
        out |= dict.fromkeys(places, v)
        at = m.end()
    return out | {p: rest for p in range(1, many + 1) if rest and p not in out}


def by_number(text: str, open_: dict[str, list[str]], fits) -> dict[str, str]:
    """{question: answer}. `fits(words, question, options)` is the answer in the question's own terms, or ""."""
    text, names = " ".join(text.replace("\u2019", "'").split()), list(open_)
    if len(names) < 2:
        return {}
    if found := _sets(text, len(names)):
        return {q: a for p, v in found.items() if takes_yes(q := names[p - 1], open_[q]) and (a := fits(v, q, open_[q] or ["Yes", "No"]))}
    if found := _pieces(text, len(names)):
        return {q: v for p, w in found.items() if (v := fits(w, (q := names[p - 1]), open_[q]))}
    return {}


def in_order(text: str, open_: dict[str, list[str]], fits, sure) -> dict[str, str]:
    """One short answer for each question, in their order. `sure(question, words)`: whether that can be its answer at all."""
    parts, names = _split(" ".join(text.replace("\u2019", "'").split())), list(open_)
    if len(names) < 2 or len(parts) != len(names) or any(len(p.split()) > 6 or re.match(r"(?:for|to|about) (?:that|this|it|the)\b|i (?:guess|think)\b", p, re.I) for p in parts):
        return {}

    def fit(p: str, q: str) -> str:
        v = fits(p, q, open_[q])
        return v if v and sure(q, v) and (takes_yes(q, open_[q]) or not re.fullmatch(r"yes|no", v, re.I)) else ""

    said = {q: fit(p, q) for q, p in zip(names, parts, strict=True)}
    if all(said.values()) and (len(parts) > 2 or any(open_.values()) or all(re.match(r"[A-Z]|\$?\d", p) for p in parts)):
        return said  # "louder and faster" are no answers to "Current Company" and "Current Title"
    # "Costa Mesa, and yes": the other way round, when every answer is a choice of one question only
    ways = [[q for q in names if open_[q] and fit(p, q)] for p in parts]
    if all(len(w) == 1 for w in ways) and len({w[0] for w in ways}) == len(names):
        return {w[0]: fit(p, w[0]) for w, p in zip(ways, parts, strict=True)}
    return {}


_BETWEEN = re.compile(r"(?:\b(?:i|i'm|i've|i'd|i'll|am|can|do|speak|know|use|used|have|work|worked|with|write|code|program|in|and|also|plus|then|the|a|an|for|is|it's|are|my|both|so|um|uh|well|okay|ok|yeah|say|put|tick|check|pick|select|choose|please|fluent|fluently|languages?|programming|just|only|mostly)\b|[\s,.;:&!])*", re.I)


def by_name(text: str, open_: dict[str, list[str]]) -> dict[str, str]:
    """ "I speak English and Spanish, and I know Python and Java": every name is a choice of one question only, and nothing else is said."""
    text, of = " ".join(text.replace("\u2019", "'").split()), {}
    for q, options in open_.items():
        for o in options:
            of.setdefault(o.strip().lower(), []).append((q, o.strip()))
    names = sorted((n for n in of if len(n) > 1 and n not in ("yes", "no", "none", "other")), key=len, reverse=True)
    if len(names) < 2:
        return {}
    hits = list(re.finditer(rf"(?<![\w+#])(?:{'|'.join(map(re.escape, names))})(?![\w+#])", text, re.I))
    if len(hits) < 2 or not _BETWEEN.fullmatch(re.sub(rf"(?<![\w+#])(?:{'|'.join(map(re.escape, names))})(?![\w+#])", " ", text, flags=re.I)):
        return {}
    out: dict[str, list[str]] = {}
    for m in hits:
        if len(whose := of[m[0].lower()]) != 1:
            return {}
        q, o = whose[0]
        out.setdefault(q, [])
        if o not in out[q]:
            out[q].append(o)
    return {q: ", ".join(v) for q, v in out.items()}


def takes_yes(question: str, options: list[str]) -> bool:
    if options:
        return any(re.match(r"\W*(?:yes|no)\b", o, re.I) for o in options)
    return re.match(r"\W*(?:are|is|do|does|did|have|has|had|will|would|can|could|may|were|was|should)\b", question, re.I) is not None


_FILL = r"(?:(?:um|uh|thank you|thanks|well|so|like|oh|okay|ok|just|probably|maybe|i guess|i think|it's|it is|that's|i am|i'm|i'd say|let's say|put|pick|select|choose|say|go with|let's go with|make it|write|enter|use|the|a|an)\b[\s,]*)*"
_TAIL = r"(?:[\s,.!]+(?:please|thanks|thank you|i guess|i think|one|option|then|actually))*[\s.,!]*$"
_NOTHING = re.compile(rf"\W*{_FILL}(?:none|nothing|nobody|no one|n/?a|n\.a\.|not applicable|(?:that |it |this )?(?:doesn't|does not) apply(?: to me)?|i (?:don't|do not) have (?:one|any|that|a \w+)|i have (?:none|no \w+)){_TAIL}", re.I)
_TEENS = "eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_SPOKEN = [(r"\bplus plus\b", "++"), *((rf"\b{w}\b", str(i)) for i, w in enumerate(_TEENS, 11)), *((rf"\b{w}\b", str(10 * i)) for i, w in enumerate("twenty thirty forty fifty".split(), 2)), (r"\b(?:c|see) sharp\b", "c#"), *((rf"\b{w}\b", str(i)) for i, w in enumerate(_COUNT, 1))]


def _plain(text: str) -> str:
    low = text.lower().replace("\u2019", "'")
    for rx, to in _SPOKEN:
        low = re.sub(rx, to, low)
    low = re.sub(r"\b([2-5])0 ([1-9])\b", r"\1\2", low)  # thirty four
    low = re.sub(r"(\d) plus\b", r"\1+", re.sub(r"(?<=\w) to (?=\d)", " ", low))  # "six to nine months" is 6-9 months
    return " ".join(re.sub(r"[^a-z0-9+#%.' ]|\.(?!\d)", " ", re.sub(r" (?=\+\+)", "", low)).split())


def _stem(word: str) -> str:
    return re.sub(r"(?:'s|s'|s)$", "", word) if len(word) > 3 else word


def one_choice(text: str, options: list[str]) -> str:
    """The choice that a few words mean when one question is open: "python three", "the second one", "bachelor's", "no"."""
    if not options or len(text.split()) > 14:
        return ""
    if m := re.fullmatch(rf"\W*{_FILL}(?:(?:number|option|choice|answer) )?(?:(?P<o>{'|'.join(_ORDER)}|last)(?: (?:one|option|choice|answer))?|(?<=\w )(?P<d>\d|{'|'.join(_COUNT)})){_TAIL}", text, re.I):
        w = (m["o"] or m["d"]).lower()
        if m["o"] or re.search(r"\b(?:number|option|choice|answer)\b", text, re.I):
            i = len(options) - 1 if w == "last" else _ORDER.index(w) if w in _ORDER else int(w) - 1 if w.isdigit() else _COUNT.index(w)
            return options[i] if 0 <= i < len(options) else ""
    said, lines = re.sub(rf"^{_FILL}|{_TAIL}", "", _plain(text), flags=re.I).strip(), [_plain(o) for o in options]
    if not said:
        return ""
    if len(same := [i for i, o in enumerate(lines) if o == said]) == 1:
        return options[same[0]]
    if m := re.fullmatch(r"(yes|yeah|yep|yup|sure|no|nope|nah|not (?:really|yet|now|at the moment|right now))(?: (?:i (?:do|am|have|can|will|did|don't|do not|have not|haven't|am not|can't|won't)|sir|not right now|not yet))?", said):
        want = r"(?:yes|i (?:am|do|have|can|will|agree|acknowledge)\b(?! not| never))" if re.match(r"y|sure", m[1]) else r"(?:no\b|not\b|never|i (?:(?:am|do|have|can|will) (?:not|never)|don't|haven't|can't|won't))"
        hits = [i for i, o in enumerate(lines) if re.match(want, o)]
        return options[hits[0]] if len(hits) == 1 else ""
    words = [_stem(w) for w in said.split()]
    hits = [i for i, o in enumerate(lines) if set(words) <= {_stem(w) for w in o.split()}]
    whole = _plain(text)
    firsts = [i for i in hits if lines[i].startswith((said, whole))]  # "I am willing to relocate", beside "I am not willing to relocate"
    if not hits and not firsts:  # "I don't have an ACT score" is "I don't have ACT score"
        bare = lambda t: re.sub(r"\b(?:an?|the|any) ", "", t)  # noqa: E731
        hits = [i for i, o in enumerate(lines) if bare(o) == bare(whole)]
    return options[hits[0]] if len(hits) == 1 else options[firsts[0]] if len(firsts) == 1 else ""


def nothing(text: str) -> bool:
    """ "None", "I don't have one", "not applicable"."""
    return _NOTHING.fullmatch(text.replace("\u2019", "'")) is not None


_SMALL_WORDS = {"other", "others", "none", "all", "na", "both", "same", "yes", "no", "maybe", "not sure", "n/a"}
_UMS = {"um", "uh", "uhm", "er", "and", "also", "plus", "then", "or", "well", "so", "like", "okay", "ok", "for", "as", "is", "to", "the"}
_TOKEN = re.compile(r"[a-z0-9]+(?:\+\+|\+|#)?(?:'[a-z]+)?|[.,;:!?\u2013\u2014()]")


def _tokens(text: str) -> list[str]:
    low = re.sub(r"(?<=\b[a-z])\.(?=[a-z]\b)", "", text.lower().replace("\u2019", "'"))  # u.s. is us
    return _TOKEN.findall(re.sub(r"(?<=\w)'s\b", "s", low))


def _denied(said: list[str], at: int) -> bool:
    """ "I'm not a current contractor": the words right before it, in the same part of the sentence."""
    before = []
    for t in reversed(said[max(0, at - 5) : at]):
        if not t[0].isalnum() or t in ("um", "uh", "uhm", "er", "yes", "yeah"):
            break
        before.append(t)
    return any(re.fullmatch(r"not|never|no|without|\w+n't", t) for t in before)


def as_listed(text: str, open_: dict[str, list[str]]) -> dict[str, list[str]]:
    """{question: its choices that stand in what was said, word for word, in the order of saying}. A choice that two
    questions have is nobody's; "other" and a bare number count only when nothing else is said beside them."""
    said = _tokens(text)
    words = [(i, t) for i, t in enumerate(said) if t[0].isalnum()]
    plain = [t for _, t in words]

    def alone(a: int, b: int) -> bool:
        before, after = words[a][0] - 1, words[b - 1][0] + 1
        return (before < 0 or not said[before][0].isalnum() or said[before] in _UMS) and (after >= len(said) or not said[after][0].isalnum() or said[after] in _UMS)

    spans: list[tuple[int, int, str, str]] = []
    for q, options in open_.items():
        for o in options:
            want = [t for t in _tokens(o) if t[0].isalnum()]
            if not want or " ".join(want) in ("yes", "no"):
                continue
            month = len(want) == 1 and re.fullmatch(r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*", want[0])
            small = " ".join(want) in _SMALL_WORDS or len(want) == 1 and want[0][0].isdigit()
            for a in range(len(plain) - len(want) + 1):
                if plain[a : a + len(want)] == want and (not small or alone(a, a + len(want))) and not (month and plain[a + 1 : a + 2] and plain[a + 1][0].isdigit()):
                    spans.append((a, a + len(want), q, o))
            tail = want[1:] if want[0] in ("yes", "no") else []
            if len(tail) > 2 and not {"not", "no", "never", "don't"} & set(tail):  # "I was formerly employed or contracted" is "Yes, formerly ..."
                for a in range(len(plain) - len(tail) + 1):
                    if plain[a : a + len(tail)] == tail and not _denied(said, words[a][0]):
                        spans.append((a, a + len(tail), q, o))
            if re.search(r"\b(?:yes|not|no|never|none|don't|without)\b", o, re.I) is None:
                spans = [x for x in spans if x[3] is not o or x[2] != q or not _denied(said, words[x[0]][0])]
    # The longest at a place is what was meant: "Software Engineering", and not "Engineering".
    kept = [x for x in spans if not any(y is not x and y[0] <= x[0] and x[1] <= y[1] and y[1] - y[0] > x[1] - x[0] for y in spans)]
    out: dict[str, list[str]] = {}
    for a, b, q, o in sorted(kept):
        if any((c, d) == (a, b) and other != q for c, d, other, _ in kept):
            continue
        if o not in out.setdefault(q, []):
            out[q].append(o)
    for q, named in out.items():
        if nobody := [o for o in named if re.match(r"\W*none of\b", o, re.I)]:
            out[q] = nobody[:1]  # "None of the above, meaning I am not a citizen of ..."
    return {q: v for q, v in out.items() if v}


_BREAK = re.compile(r"\s*(?:[;\n]+|,(?!\d)|[.!](?=\s|$)|\b(?:um|uh|uhm|er)\b|\b(?:and|then|also)\b(?= (?:yes|yeah|no|nope)\b))[\s,.]*|(?<=\w)\s+(?=(?:yes|yeah|yep|no|nope)\b)|(?<=\bno)\s+(?=\w)|(?<=\byes)\s+(?=\w)|(?<=\bnope)\s+(?=\w)|(?<=\byeah)\s+(?=\w)", re.I)
_GOES_ON = re.compile(r"(?:i|i'm|i've|i'd|i'll|we|not|never|it|it's|that|that's|there|they|my|please|thanks|sir|absolutely|definitely|of course|for sure)\b", re.I)
_SAYS = re.compile(r"\W*(?P<v>yes|yeah|yep|yup|sure|no|nope|nah)\b[\s,.]*(?P<rest>.*)", re.I | re.S)


_TELLS = re.compile(r"\b(?:why|describe|explain|tell (?:us|me)|share|summary|summari[sz]e|projects?|achievements?|accomplishments?|challeng\w+|experiences?|proud\w*|interests? you|about yourself|how (?:would|have|did) you)\b", re.I)  # answered in a sentence
_HOW_MANY = re.compile(r"\bhow (?:many|much|long)\b|\byears?\b|\bhours?\b", re.I)
_A_YES = re.compile(r"(?:^|[,.;!])\W*(?:and |then )?(?:yes|yeah|yep|no|nope)\W*(?:$|[,.;!])", re.I)  # an answer of its own


def one_answer(words: str, question: str, options: list[str], sure) -> str | None:
    """What a piece of a reply says to this question; None when it can be no answer to it."""
    words = words.strip(" ,.;:!?\n")
    if options:
        listed = as_listed(words, {question: options}).get(question, [])
        covered = sum(len([t for t in _tokens(o) if t[0].isalnum()]) for o in listed)
        said = [t for t in _tokens(words) if t[0].isalnum() and t not in _UMS]
        if listed and covered >= len([t for t in said]):
            return ", ".join(listed)
    if (m := _SAYS.match(words)) and takes_yes(question, options):
        v = "Yes" if m["v"].lower()[0] in "ys" else "No"
        if m["rest"] and (len(m["rest"].split()) > 14 or not _GOES_ON.match(m["rest"]) or re.match(r"\w+[.;!\n]", words)):
            return None
        return v if not options or sum(re.match(rf"\W*{v}\b", o, re.I) is not None for o in options) == 1 else None
    if m:
        return None
    if options:
        return one_choice(words, options) or None
    if takes_yes(question, options) or len(words.split()) > (60 if _TELLS.search(question) and not _HOW_MANY.search(question) else 6) or _A_YES.search(words) or re.match(r"(?:to|for|about|on|in|that|this|it|but|because|if|i (?:guess|think))\b", words, re.I):
        return None
    return words if words and sure(question, words) else None


def one_each(text: str, open_: dict[str, list[str]], sure) -> dict[str, str]:
    """ "No. Yes.", "uh mountain yes", "yes, local to NYC. no. no": as many answers as questions, one after the other, with
    nothing left over. {} when it can be divided in two ways that say different things."""
    names = list(open_)
    if not 2 <= len(names) <= 14 or len(text) > 1200:
        return {}
    cuts, at = [], 0
    for m in _BREAK.finditer(text):
        if text[at : m.start()].strip(" ,.;:!?\n"):
            cuts.append((at, m.start()))
        at = m.end()
    if text[at:].strip(" ,.;:!?\n"):
        cuts.append((at, len(text)))
    if not len(names) <= len(cuts) <= 40:
        return {}
    ways: list[dict[int, tuple[str, ...]]] = [{0: ()}]  # after each question: {pieces used: the answers so far}
    twice = object()
    for q in names:
        now: dict = {}
        for used, said in ways[-1].items():
            for end in range(used + 1, min(len(cuts), used + 8) + 1):
                v = one_answer(text[cuts[used][0] : cuts[end - 1][1]], q, open_[q], sure)
                if v is not None:
                    mine = twice if said is twice else (*said, v)
                    now[end] = mine if end not in now or now[end] == mine else twice
        ways.append(now)
    done = ways[-1].get(len(cuts))
    return dict(zip(names, done, strict=True)) if done and done is not twice else {}
