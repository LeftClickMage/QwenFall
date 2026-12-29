"""What the bubble says once YouTube's Ask panel has answered.

The owner, 28 December: the bubble had the whole answer of the panel, and under it the websites of the cards below it.
"The answer on the top right should never be a copy of the gemini ask panel answer, that would be useless. The answer should be
a very very summarized version, if the answer is very short (and cannot be summarized further), just copy it quickly."

  without_cards(texts)  the panel's text up to the cards of websites
  stays(question, said) whether it is of use only whole, and so stays in the panel (a summary, steps, a long list)
  copied(said)          the answer itself when it is as short as that
  in_short(...)         one short sentence by the model on this Mac, checked against the answer; else a sentence of the answer;
                        "" when neither is safe: then it stays in the panel, too
"""

from __future__ import annotations

import re

from .look import _ask, _or_nothing
from .not_in_video import says_absent

LETTERS, WORDS = 100, 17  # copied as it is
AT_MOST = 130  # letters of the short version
SHORT_S = 2.0

# ------------------------------------------------------------------ the cards
# "leagueoffilmmakers.com", alone. Not "Node.js" and "notes.txt".
_SITE = r"(?:https?://)?(?:www\.)?(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+(?!(?:js|ts|py|md|txt|pdf|css|html?|exe|jpe?g|png|mp[34]|zip|json|cpp|sh|rs|raw|mov)\b)[a-z]{2,12}(?:/\S*)?"
_ALONE = re.compile(rf"\W*{_SITE}(?:\s*[\u203a>]\s*\S+)*(?:\s*(?:\u2197|\(?opens in (?:a )?new (?:tab|window)\)?))?\W*", re.I)
_WITH_SITE = re.compile(rf"(?P<title>\S.{{7,}}?)[\s\u00b7|\u2022-]+{_SITE}\W*", re.S)
_OVER = re.compile(r"[.!?\u2026][\"'\u201d\u2019)\]]*$")
_GOES_ON = re.compile(r"[\s,.;:!?)\]\u2019'\u201d]|[a-z]")
# "You can get it at" / "example.com": the site is a word of the sentence.
_TO_IT = re.compile(
    r"(?:[,;:(\u2013\u2014-]|\b(?:a|an|the|and|or|at|on|in|of|to|by|via|from|for|with|is|are|was|were|be|as|like|visit|see|use|uses|using|called|named|site|website|store|shop|link|links|page|buy|get|go|goes|check|his|her|their|its|than|not))\s*$",
    re.I,
)
_HEAD = re.compile(r"\W*(?:sources?|\d+ sources?|related (?:links|sites|websites|results|pages)|(?:results |more )?from the web|web results|search results|websites)\W*", re.I)


def without_cards(texts: list[str]) -> list[str]:
    """28 December: "Blackmagic Drops Prices on PYXIS 6K and Cinema Camera 6K", "leagueoffilmmakers.com" and nine more followed
    the answer. A card is a title and, on its own, the site it is from; it begins where a sentence has ended. A site that
    the answer names is a word of a sentence, or an entry of a list."""

    def after(i: int) -> bool:  # what comes next does not go on with a sentence
        return i + 1 >= len(texts) or not _GOES_ON.match(texts[i + 1])

    def over(i: int) -> bool:
        return i >= 0 and bool(_OVER.search(texts[i]))

    def card(i: int) -> bool:  # title and site, at i and i + 1
        return (
            i + 1 < len(texts) and _ALONE.fullmatch(texts[i + 1]) is not None and not _ALONE.fullmatch(texts[i]) and after(i + 1)
            and not _TO_IT.search(texts[i]) and re.match(r"[\"'\u201c(\[]?[A-Z0-9$]", texts[i]) is not None
        )  # fmt: skip

    for i, text in enumerate(texts):
        if i == 0 or texts[i - 1].endswith((":", "\u2022")):
            continue
        if over(i - 1) and _HEAD.fullmatch(text):
            return texts[:i]
        if card(i) and (over(i - 1) or card(i + 2)):
            return texts[:i]
        if not over(i - 1) or not after(i):
            continue
        if _ALONE.fullmatch(text):  # the site first, then its title
            return texts[:i]
        if (m := _WITH_SITE.fullmatch(text)) and not _TO_IT.search(m["title"]) and m["title"][0].isupper() and len(m["title"].split()) >= 3:
            return texts[:i]  # both in one
    return texts


# ------------------------------------------------------------------ what stays in the panel
_ASKED_FOR = re.compile(r"\s*Answer in a concise way\.\s*$", re.I)
_WHOLE = re.compile(
    r"\bsummar(?:y|ies|i[sz]e)\b|\bwhat(?:'s| is| was)? (?:this|it|the|that)(?: (?:\w+ )?(?:video|one|clip|episode|podcast|lecture|talk|interview))?(?: is)?(?: all)? about\b"
    r"|\b(?:main|key) (?:points?|ideas?|takeaways?|arguments?|topics?)\b|\btakeaways?\b|\bchapters?\b|\b(?:overview|outline|recap|breakdown|rundown)\b"
    r"|\bwhat (?:happens|happened|does (?:he|she|they|the \w+) (?:talk about|cover|discuss|go over|do))\b(?=\W*$| in (?:this|the|that)\b)|\bwhat topics\b",
    re.I,
)
_MANY = re.compile(
    r"\b(?:list|each|every|all (?:the|of|his|her|their)|step[\s-]by[\s-]step|steps|instructions|recipe|ingredients|in detail|detailed|explain|describe|walk me through|elaborate|compar(?:e|es|ed|ing|ison)|differences?|versus|vs|pros and cons|advantages|settings)\b"
    r"|^\W*(?:how (?:do|can|would|should|to|does (?:he|she|they|the \w+)) (?:you |i |we |one )?(?:make|makes|build|do|set|install|fix|cook|create|get|use|solve|clean|change|repair|bake|draw|edit|assemble|replace|write|connect|configure|prepare|grow|learn)\b)"
    r"|\bwhat (?:are|were) (?:the|his|her|their|some)\b|\bwhich (?:\w+ )?\w+s (?:are|were|does|do|did)\b",
    re.I,
)
_ENTRY = re.compile(r"^\s*(?:[-*\u2022]|\d{1,2}[.)])\s+\S", re.M)


def plain_question(question: str) -> str:
    return _ASKED_FOR.sub("", question).strip()


def copied(said: str) -> str:
    """The answer, when nothing can be left out of it."""
    bare = " ".join(said.split())
    return bare if len(bare) <= LETTERS and len(bare.split()) <= WORDS and not _ENTRY.search(said) else ""


def sums_up(question: str) -> bool:
    return bool(_WHOLE.search(plain_question(question)))


def stays(question: str, said: str) -> bool:
    """Of a summary, a recipe or a comparison one sentence is of no use."""
    asked = plain_question(question)
    if sums_up(asked):
        return True
    if copied(said) or says_absent(said):
        return False
    entries = len(_ENTRY.findall(said))
    if _MANY.search(asked):
        return len(said) > 120 or entries >= 2
    return entries >= 3 and not re.match(r"\W*(?:who|when|is|are|was|were|does|do|did|can|how (?:much|many|long|old|tall|big|far|fast|heavy))\b", asked, re.I)


# ------------------------------------------------------------------ one sentence
SHORT_PROMPT = """Somebody asked about a video: "{question}"
The answer they got:
{said}

Tell them only the one thing that they asked for, in one plain, complete sentence of at most 12 words. Take the names and numbers from that answer, exactly as they are written there. No other details. If the answer prefers one thing for one reason and another for a second, say both. Reply with only the sentence."""
_COUNT = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12", "half": "half", "twice": "twice", "double": "double"}
_NUMBER = re.compile(r"[$\u20ac\u00a3\u00a5]?\s?\d(?:[\d.,:/]*\d)?(?:\s?(?:%|\u00b0[CF]?|[a-zA-Z]+))?")
_NOT = re.compile(r"\b(?:not|no|never|none|nobody|nothing|neither|without|cannot|isn|aren|wasn|weren|doesn|don|didn|won|can't|couldn|unclear|unknown)\b", re.I)
_BUT = re.compile(r"^(?:however|but|although|though|that said|on the other hand|still|yet|unless|except|only if)\b", re.I)
_CHOOSES = re.compile(r"\b(?:which|winner|wins|better|best|recommend|prefer|should|worth)\b", re.I)
_SENTENCES = re.compile(r"(?<!\bDr)(?<!\bMr)(?<!\bMs)(?<!\bMrs)(?<!\bSt)(?<!\bvs)(?<!\bNo)(?<=[.!?])[\"')\u201d]?\s+(?=[\"'(\u201c]?[A-Z0-9$-])")
_SMALL = frozenset(
    "the and that this with for from are was were his her their its they them she has have had but not you your who what which when where how much many does did will would can could should about into than then there here"
    " video says said costs cost called named named made makes just also over more most very being been one".split()
)


def _level(text: str) -> str:
    return re.sub(r"(?<=\d),(?=\d{3}\b)", "", " ".join(text.lower().replace("\u2019", "'").split()))


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+(?:'[a-z]+)?", text.replace("\u2019", "'"))


def _stem(word: str) -> str:
    word = re.sub(r"'s?$", "", word.lower())
    return re.sub(r"(?:ing|ed|es|s|ly)$", "", word) if len(word) > 4 else word


def true_to(short: str, question: str, said: str) -> bool:
    """Every number with its unit, every name and nearly every other word stands in the answer (or was asked with), and it says
    yes where that says yes."""
    all_of, known = _level(said), {_stem(w) for w in _words(said)}
    asked = {_stem(w) for w in _words(question)}
    for m in _NUMBER.finditer(short):
        number = _level(m[0])
        bare = re.sub(r"\s*[a-z%\u00b0]+$", "", number)
        at = re.search(rf"(?<![\d.:]){re.escape(bare)}(?![\d]|[.:]\d)", all_of)
        if at is None:
            return False
        unit = number[len(bare) :].strip()
        if unit and unit not in _SMALL and unit not in known and _stem(unit) not in known and not re.search(rf"{re.escape(bare)}\s?{re.escape(unit)}", all_of) and (len(unit) <= 4 or _stem(unit) not in asked):
            return False  # "16 kg" for "16 mm"
    for w in _words(short):
        if (n := _COUNT.get(w.lower())) and w.lower() != "one" and not re.search(rf"\b(?:{n}|{w.lower()})\b", all_of):
            return False
    words = _words(short)
    names = [w for i, w in enumerate(words) if i and w[:1].isupper() and len(w) > 1]
    if any(_stem(w) not in known and _stem(w) not in asked for w in names):
        return False
    heavy = [w for w in words if len(w) > 3 and w.lower() not in _SMALL and not w[0].isdigit()]
    strange = [w for w in heavy if _stem(w) not in known and _stem(w) not in asked and not any(k[:5] == _stem(w)[:5] for k in known if len(k) >= 5)]
    if len(strange) > max(1, len(heavy) // 4):
        return False
    begins = re.match(r"\W*(yes|no)\b", said, re.I)
    mine = re.match(r"\W*(yes|no)\b", short, re.I)
    first = _SENTENCES.split(said.strip(), maxsplit=1)[0]
    if begins and mine and begins[1].lower() != mine[1].lower() or mine and not begins and (mine[1].lower() == "yes" or not _NOT.search(first)):
        return False
    if _CHOOSES.search(question) and any(_BUT.match(s) for s in _SENTENCES.split(said)) and not re.search(r"\b(?:but|however|while|although|though|overall)\b", short, re.I):
        return False  # "the winner is the 3a": "However, the 3 remains the better one overall"
    if bool(_NOT.search(short)) and not _NOT.search(said) or says_absent(said) and not _NOT.search(short):
        return False
    return not (begins and not mine and bool(_NOT.search(first)) != bool(_NOT.search(short)))


def _cut(sentence: str) -> str:
    """A sentence without what is only added to it. Never without a "but" or an "only if"."""
    out = " ".join(re.sub(r"\s*[(\[][^()\[\]]*[)\]]", lambda m: m[0] if len(m[0]) <= 6 else "", sentence).split())
    # "The video is about the X, a compact, screenless camera that ...": what X is may go, once the sentence has its verb.
    if len(out) > LETTERS and (m := re.search(r", (?:a|an) (?=\S)", out)) and m.start() > 25 and re.search(r"\b(?:is|are|was|were|has|have|uses?|used|costs?|shows?|made)\b", out[: m.start()]):
        if not re.search(r"\b(?:but|unless|only|except|however|not|and (?:a|an|the))\b|, (?:is|are|was|were|has|costs?)\b", out[m.start() :], re.I):
            out = out[: m.start()]
    while len(out) > LETTERS:
        # Not at any comma: "a compact, screenless camera", "A, B and C".
        cut = next((m.start() for m in re.finditer(r", (?:which|who|where|while|with|because|since|so|along|as well as|compared|\w{3,}(?:ing|ed))\b|; | \u2013 | \u2014 | (?:which|while|because|compared (?:to|with)|as well as) ", out) if m.start() > 25), 0)
        if not cut or re.search(r"\b(?:but|unless|only|except|however|not)\b", out[cut:], re.I):
            return ""
        out = out[:cut].rstrip(" ,;")
    return out.rstrip(" ,;:") + ("" if out.endswith((".", "!", "?")) else ".")


def extract(question: str, said: str) -> str:
    """The sentence of the answer that has what was asked for, shortened; "" when it would say something else alone."""
    parts = [p.strip(" -\u2022\n") for line in said.split("\n") for p in _SENTENCES.split(line.strip())]
    parts = [p for p in parts if p]
    if not parts:
        return ""
    asked = plain_question(question).lower()
    at = 0
    if re.search(r"\bhow (?:much|many|long|old|tall|big|far|fast|heavy|large)\b|\b(?:price|cost|date|year)\b|^when\b", asked):
        money = re.search(r"\bhow much\b|\bprice\b|\bcosts?\b", asked)
        fits = re.compile(r"[$\u20ac\u00a3\u00a5]\s?\d|\d\s?(?:dollars|euros|pounds|bucks|cents)" if money else r"\d")
        if not fits.search(parts[0]) and not says_absent(parts[0]):
            at = next((i for i, p in enumerate(parts) if fits.search(p)), 0)
    if at + 1 < len(parts) and _BUT.match(parts[at + 1]):
        return ""  # "However, the other one is better overall"
    if at and re.match(r"(?:it|he|she|they|this|that|these|those|its|his|her|their|however|but|also)\b", parts[at], re.I) and len(parts[at]) < 25:
        return ""
    return _cut(parts[at])


async def wake(provider) -> None:
    """While the panel still writes. 28 December, live: the model had been let go, its first words took over two seconds, and
    "What camera is this?" stayed in the panel."""
    await _ask(provider, "Say ok.", None, 1, 10.0)


async def in_short(provider, question: str, said: str, within: float = SHORT_S) -> tuple[str, str]:
    """(the sentence, "model" or "extract"); ("", "") when there is none that is safe."""
    asked = plain_question(question)
    reply = await _ask(provider, SHORT_PROMPT.format(question=asked.replace('"', "'"), said=said[:2500]), None, 48, within)
    reply = re.sub(r"^(?:answer|short answer|sentence)\s*:\s*", "", reply.strip("\"'`\u201c\u201d* "), flags=re.I)
    if _or_nothing(reply, AT_MOST + 1) and len(reply) <= AT_MOST and len(_SENTENCES.split(reply)) == 1 and reply.count(";") < 2 and reply[-1] not in ",:" and true_to(reply, asked, said):
        return reply[0].upper() + reply[1:] + ("" if reply[-1] in ".!?" else "."), "model"
    part = extract(question, said)
    return (part, "extract") if part else ("", "")
