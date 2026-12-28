"""A name that the user spells: "Search up LARC water bottle, L-A-R-Q water bottle" is "Search up LARQ water bottle".

26 December, the owner: "failed to understand that L-A-R-Q is how they spell it, take some time to understand the text if it has
multiple words with dashes in it. If it doesn't have dashes, you can do what you are doing right now". So: text without spelled
letters comes back as it is, at once. With them, the word that sounds or looks like the letters gets that spelling, and what was
said a second time goes. Only when no word fits, the small model on this Mac is asked (`understood`).
"""

from __future__ import annotations

import asyncio
import re
from difflib import SequenceMatcher

from .types import Message

TIMEOUT_S = 5.0
_L = r"[^\W\d_]"
_EDGE, _END = r"(?<![\w/.@=+*\u2019'-])", r"(?![\w/@=+*]|[-.\u2019']\w)"
_RUN = re.compile(
    rf"{_EDGE}(?:"
    rf"(?P<dash>{_L}(?:\s?[-\u2010-\u2013]\s?(?:double[\s-])?{_L}{{1,2}}(?![^\W\d_]))+)"  # L-A-R-Q, F-I-V-E-double R, L-A-RQ
    r"|(?P<dot>[A-Z](?:\.\s?[A-Z]){2,}\.?)"  # L.A.R.Q.
    r"|(?P<gap>[A-Z](?:,?\s(?:double\s)?[A-Z]){2,}|[a-z](?:\s(?:double\s)?[a-z]){2,})"  # L A R Q
    rf"){_END}"
)
_HINT = re.compile(rf"\b{_L}[-.\s\u2010-\u2013]\s?{_L}\b|\bwith\s+an?\s+\W?{_L}\b|\bas\s+in\b", re.I)
_AS_IN = re.compile(r"\b([A-Za-z])\s+(?:as\s+in|like\s+in|for)\s+([A-Za-z]+)\b(,?)")
# Acronyms that people say letter by letter. Alone they are no spelling of a word nearby.
_KNOWN = set(
    "abc faq asap usa ussr diy fbi cia nasa ymca ymcas sos rtx gtx rgb pdf html css url http https gps atm dna rna mri suv lgbt lgbtq wasd xyz xyzw xywh ceo cfo cto phd mba gpa sat act lsat mcat apush"
    " nba nfl nhl mlb wwe ufc gop irs epa fda cdc nyc nyu ucla usc mit nsa dui rip vip lol omg btw idk tbd eta aka rsvp aarp naacp ncaa aclu led oled qled lcd".split()
)
_AS_WRITTEN = re.compile(
    r"\b(?:with|without|including)\s+(?:the\s+|all\s+)?(?:dashes|hyphens|dots|periods|spaces)\b|\bletter\s+(?:by|for)\s+letter\b|\bexactly\b|\bthe\s+letters\b|\bstands?\s+for\b"
    r"|\bhow\s+(?:do|does|to|would|can|is|are)\b[^,.]*\bspell|\b(?:can|could)\s+you\s+spell\b|^\W*(?:please\s+)?spell\b|\bwhat\s+does\b[^,.]*\b(?:mean|spell)\b|\b(?:options?|answers?|choose|choice|chords?|tun(?:e|ing)|grades?|notes\s+[A-G]\b)",
    re.I,
)
_TYPED = re.compile(r"\b(?:type|dictate|enter|write(?:\s+down)?)(?:\s+(?:in|out|this|that|the\s+word))?\W*$", re.I)
_FILL = r"(?:\b(?:um+|uh+|er|like|so|and|by\s+the\s+way|i\s+mean|you\s+know|no|actually|sorry|or\s+rather|or|well|ok|okay)[\s,.]+)*"
_CUE = re.compile(
    rf"[\s,.;:(\u2014-]*{_FILL}(?:\b(?P<sure>(?:(?:it|that|which|this|he|she|they|the\s+(?:name|brand|word|company|spelling))(?:['\u2019]s|\s+is|\s+gets|\s+are)?\s+)?(?:(?:actually|just|really|correctly)\s+)?"
    r"(?:spell(?:ed|ing)?|spelt|written)(?:\s+(?:it|that|out))?(?:\s+(?:like|as|is|out|with(?:\s+the)?(?:\s+letters)?))*|(?:i|you|we|they)\s+(?:spell|write)\s+(?:it|that)(?:\s+(?:like|as|with))?|and\s+the\s+spelling\s+is)"
    r"|\b(?P<weak>(?:it|that|which|this|he|she|the\s+(?:name|brand))(?:['\u2019]s|\s+is)|that|as\s+in))[\s,:]*$",
    re.I,
)
_BARE = re.compile(rf"(?P<comma>[\s,.;:(\u2014-]*){_FILL}$", re.I)
_CUE_AFTER = re.compile(
    r"[\s,]*(?:(?:that|this|which)?(?:['\u2019]s|\s*\bis)\s+(?:how\s+(?:it['\u2019]?s|it\s+is|you|they|we|i|he|she|that['\u2019]?s)\s+(?:spell(?:ed)?|spelt|writ(?:e|ten))(?:\s+(?:it|that|out))?|(?:the|its|their)\s+(?:right\s+|correct\s+)?spelling))",
    re.I,
)
_NOT = re.compile(r"[\s,.]*(?:and\s+|but\s+)?(?:not|instead\s+of|rather\s+than)\s+(?:(?:with\s+)?(?:an?\s+)?)?$", re.I)
_WITH = re.compile(
    rf",?\s+(?:(?:but|and|spelled|that['\u2019]s|it['\u2019]s|written)\s+)*with\s+an?\s+[\"\u201c']?(?P<to>{_L}|ph|PH|double\s+{_L})\b[\"\u201d']?(?:,?\s+(?:not|instead\s+of)\s+(?:with\s+)?(?:an?\s+)?[\"\u201c']?(?P<was>{_L})\b[\"\u201d']?)?(?:\s+(?:at\s+the\s+(?:end|start|beginning)|in\s+it))?"
)
_SOUNDS = ({"c", "k", "q", "ck"}, {"s", "z", "c"}, {"i", "y"}, {"ph", "v"}, {"ph", "f"})
_NO_NAMES = set(
    "a an the and or of for to in on at by with from up about that this it is are was be my your his her their our me you i he she they we what who when where how why can could would will please hey just also then"
    " search look looking find open play watch pull send text message email tell call write make create google research new note notes video videos website company page put get go want need show called named by into not no um uh".split()
)
_WORD = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")


def _sound(word: str) -> str:
    """Roughly how it sounds: "larc", "lark" and "larq" are one."""
    w = word.lower()
    for rx, to in (("^x", "s"), ("^pf", "f"), ("^wr", "r"), ("^kn", "n"), ("^wh", "w"), ("ph", "f"), ("bh", "v"), ("sch|sh", "s"), ("tch|ch|tio", "x"), ("ck|qu|q", "k"), ("c(?=[eiy])", "s"), ("c", "k"), ("x(?!$|[aeiou])", "ks"), ("z", "s"), ("gh", ""), ("g(?=[ei])", "j"), ("dg", "j")):
        w = re.sub(rx, to, w)
    w = re.sub(r"(.)\1+", r"\1", w)
    head = "a" if w[:1] in "aeiouy" else w[:1]
    return re.sub(r"(.)\1+", r"\1", head + re.sub(r"[aeiouyhw]", "", w[1:]))


def _like(word: str, letters: str) -> float:
    a, b = re.sub(r"['\u2019]s$", "", word.lower()), letters.lower()
    if a == b:
        return 1.2
    return 0.45 * SequenceMatcher(None, a, b).ratio() + 0.55 * SequenceMatcher(None, _sound(a), _sound(b)).ratio()


def _letters(run: str) -> str:
    run = re.sub(rf"\bdouble[\s-]+({_L})", r"\1\1", run, flags=re.I)
    return "".join(re.findall(_L, run))


def _in_a_row(low: str) -> bool:
    return all(ord(b) - ord(a) == 1 for a, b in zip(low, low[1:], strict=False))


def _cased(letters: str, was: str) -> str:
    """With the capitals of the word it replaces; a lower case one gets one where the letters had them."""
    if was and was.lower() == letters.lower():
        return was
    if was.isupper() and len(was) > 1 or not was and letters.isupper() and len(letters) <= 4:
        return letters.upper()
    if was and was[0].islower() and letters.islower() or not was and letters.islower():
        return letters.lower()
    return letters[:1].upper() + letters[1:].lower()


def _plain(words: list[str]) -> list[str]:
    return [w.casefold() for w in words]


def _tidy(text: str) -> str:
    text = re.sub(r"\(\s*\)", " ", text)
    text = re.sub(r"\s+([,.;:!?)])", r"\1", " ".join(text.split()))
    text = re.sub(r"(?:,\s*)+([,.;:!?])", r"\1", text)
    text = re.sub(r"([.;:!?])\s*,", r"\1", text)
    return re.sub(r"([.!?])[.,]+(?=\s|$)", r"\1", text).strip(" ,")


def _runs(text: str) -> list[re.Match]:
    out = []
    for m in _RUN.finditer(text):
        run = m[0]
        if m["dash"]:
            parts = re.split(r"\s?[-\u2010-\u2013]\s?", re.sub(r"double[\s-]", "", run))
            glued = [p for p in parts if len(p) > 1]
            if len(parts) < 3 or glued and not run.replace("double", "").isupper() or " " in re.sub(r"double\s", "", run) and run.islower():
                continue  # UV-C; a formula
        out.append(m)
    return out


def _target(words: list[re.Match], run: re.Match, letters: str, cue: str) -> tuple[int, int, float] | None:
    """The words (from, to) that sound or look most like the letters, up to three heard for one ("Gen Shin")."""
    best, at = None, run.start()
    for i, w in enumerate(words):
        for n in (1, 2, 3):
            part = words[i : i + n]
            if len(part) < n or part[0].start() < run.end() and part[-1].end() > at:
                break
            if n > 1 and any(not re.fullmatch(r"[\s.]*", part[k].string[part[k].end() : part[k + 1].start()]) for k in range(n - 1)):
                break
            said = "".join(p[0] for p in part)
            if len(said) < 2 or n == 1 and w[0].lower() in _NO_NAMES or n > 1 and (part[0][0].lower() in _NO_NAMES or part[-1][0].lower() in _NO_NAMES - {"up", "you"}):
                continue
            if abs(len(said) - len(letters)) > max(2 + (n > 1), len(letters) // 2):
                continue
            between = [x for x in words if part[-1].end() <= x.start() < at or run.end() <= x.start() < part[0].start()]
            score = _like(said, letters) - 0.02 * len(between) - 0.04 * (n - 1) - 0.05 * (w.start() > at)
            if best is None or score > best[2]:
                best = i, i + n, score
    needs = {"sure": 0.45, "weak": 0.55}.get(cue, 0.72 if len(letters) < 4 else 0.6)
    return best if best and best[2] >= needs else None


def _one(text: str, m: re.Match) -> tuple[str, bool] | None:
    """`text` with this run understood, and whether that is sure; None when it is no spelling."""
    letters = _letters(m[0])
    low = letters.lower()
    before, after = text[: m.start()], text[m.end() :]
    c, bare = _CUE.search(before), _BARE.search(before)
    cue = "sure" if c and c["sure"] else "weak" if c else ""
    cut = c.start() if c else bare.start()
    if (a := _CUE_AFTER.match(after)) is not None:
        cue, after = "sure", after[a.end() :]
    if cue != "sure" and (low in _KNOWN or _in_a_row(low) or len(letters) < 3):
        return None
    words = list(_WORD.finditer(text))
    found = _target(words, m, letters, cue)
    if found is None and _TYPED.search(before):
        return None
    if found is None:
        # No word is meant by it: then the letters are the name. "E A D G B E" are strings of a guitar.
        if m["dot"] and cue != "sure" or len(letters) < 4 and not cue or set(low) <= set("abcdefg"):
            return None
        return before + _cased(letters, "") + after, not (cue or before.rstrip()[-1:] == ",")
    i, j, _ = found
    was = text[words[i].start() : words[j - 1].end()]
    own = m2[0] if (m2 := re.search(r"['\u2019]s$", was)) and not low.endswith("s") else ""
    name = _cased(letters, was[: len(was) - len(own)] if j - i == 1 else was.split()[0]) + own
    if words[i].start() > m.start():  # the letters came first: that place stays, and what is said again goes
        mid = [w for w in words if m.end() <= w.start() < words[i].start()]
        rest = words[j:]
        n = len(mid)
        head = before + name
        if not n:
            return head + text[words[j - 1].end() :], True
        if _plain([w[0] for w in rest[:n]]) == _plain([w[0] for w in mid]):
            return head + text[m.end() : mid[-1].end()] + text[rest[n - 1].end() :], True
        return head + text[m.end() : words[i].start()] + name + text[words[j - 1].end() :], True
    pre, mid = words[:i], [w for w in words[j:] if w.end() <= cut]
    tail = list(_WORD.finditer(after))
    head = text[: words[i].start()] + name
    for k in range(len(mid), -1, -1):  # "water bottle" and then, before the letters, "the"
        same, again = _plain([w[0] for w in mid[:k]]), _plain([w[0] for w in mid[k:]])
        if (k or again) and _plain([w[0] for w in tail[:k]]) == same and (not again or _plain([w[0] for w in pre[-len(again) :]]) == again):
            kept = text[words[j - 1].end() : mid[k - 1].end()] if k else ""
            return head + kept + (after[tail[k - 1].end() :] if k else after), True
    return head + text[words[j - 1].end() : cut] + " " * (not after[:1] or after[0].isalnum()) + _joined(after, bare["comma"] if not c else ","), True


def _joined(after: str, comma: str) -> str:
    """What follows the letters. "Marc, that's M-A-R-C about it": the pause was for the spelling."""
    return after.removeprefix(")") if after.startswith(")") else after


def _with_a_letter(text: str) -> str:
    """ "LARC with a Q". Nothing is changed when it is not clear which letter goes."""
    if (m := _WITH.search(text)) is None:
        return text
    after = text[m.end() :]
    words = list(_WORD.finditer(text[: m.start()]))[-3:]
    to = m["to"].lower().replace("double ", "")
    named = [w for w in words if w.start() > 0 and w[0][0].isupper() and len(w[0]) > 2]
    if not named or not (m["to"].isupper() or len(to) > 1) or re.match(r"\s+[^\W\d_]+", after) and not re.match(r"\s+(?:that|and|on|to|in|for|from|at|about|a\s+(?:message|text|note)|is|was|are|will)\b", after):
        return text
    for w in reversed(named):
        low = w[0].lower()
        was = [m["was"].lower()] if m["was"] else [x for s in _SOUNDS if to in s for x in s - {to}]
        if to in low and not m["was"]:
            return text[: m.start()] + after
        if to == "h" and not m["was"] and (low == "jon" or low[-1] == "a" or low[0] == "t"):
            new = "john" if low == "jon" else low + "h" if low[-1] == "a" else "th" + low[1:]
            return text[: w.start()] + _cased(new, w[0]) + text[w.end() : m.start()] + after
        near = [p for x in was for p in (low.find(x),) if p >= 0]
        if not near:
            continue
        # The first letter is what one tells apart by ear ("Catherine with a K"), else the last that fits.
        x, p = max(((x, low.rfind(x)) for x in was if x in low), key=lambda q: (len(q[0]), q[1]))
        if m["was"] is None and low[0] in was and not (to == "q"):
            x, p = low[0], 0
        new = low[:p] + to + low[p + len(x) :]
        new = new.upper() if w[0].isupper() else new[:1].upper() + new[1:]
        if text[: w.start()].rstrip()[-1:] == "," and new.lower() in _plain(_WORD.findall(text[: w.start()])):
            return text[: w.start()] + after  # "Mark Ruffalo, Marc with a K"
        return text[: w.start()] + new + text[w.end() : m.start()] + after
    return text


def _said_as_in(text: str) -> str:
    """ "L as in lemon, A as in apple" -> "L-A"."""
    hits = [m for m in _AS_IN.finditer(text) if m[1].lower() == m[2][0].lower()]
    if len(hits) < 3:
        return text
    a, b = hits[0], hits[-1]
    between = "".join(text[x.end() : y.start()] for x, y in zip(hits, hits[1:], strict=False))
    if re.sub(r"[\s,.]|\band\b", "", between):
        return text
    return text[: a.start()] + "-".join(m[1].upper() for m in hits) + text[b.end() - len(b[3]) :]


def _read(text: str) -> tuple[str, bool]:
    if not _HINT.search(text) or len(text) > 2000 or _AS_WRITTEN.search(text):
        return text, True
    now, sure = _said_as_in(text), True
    if now == text and not _runs(text):
        now = _with_a_letter(text)
        return (_tidy(now) if now != text else text), True
    # "L-A-R-Q, not L-A-R-C": the other one is what was heard.
    wrong = []
    for m in reversed(_runs(now)):
        if n := _NOT.search(now[: m.start()]):
            wrong.append(_letters(m[0]).lower())
            now = now[: n.start()] + ("," if n.start() == 0 else "") + now[m.end() :]
    changed, spot = now != text, 0
    for _ in range(6):
        m = next((m for m in _runs(now) if m.start() >= spot and not _quoted(now, m)), None)
        if m is None:
            break
        if (done := _one(now, m)) is None:
            spot = m.end()
            continue
        now, ok = done
        sure, changed, spot = sure and ok, True, 0
    if not changed:
        return text, True
    if sure and re.search(r"\bwith\s+an?\s+[A-Z]\b", now):
        now = _with_a_letter(now)
    return _tidy(now), sure


def _quoted(text: str, m: re.Match) -> bool:
    return len(re.findall(r'["\u201c\u201d]', text[: m.start()])) % 2 == 1


def spelled_out(text: str) -> str:
    """`text` with the spelled name in its place, once; `text` itself when nothing is spelled."""
    return _read(text)[0]


PROMPT = """Someone spoke to their computer and spelled a word letter by letter, because speech recognition may have written it wrong:
{text}

Write what they want, once, with the word spelled {word}. Replace the words that were meant by it, leave out the spelling and what was said twice, and change nothing else.

"Text my cousin Deck Lynn, D-E-C-L-A-N, that I am late" = Text my cousin Declan that I am late
"Look up reviews of the new bike, G-I-A-N-T" = Look up reviews of the new Giant bike

Reply with only that one line."""


def checked(text: str, said: str, word: str) -> str:
    """The model's line, when it has the letters and else only the user's own words, nearly all of them; "" when not."""
    line = next((x for x in said.strip().splitlines() if x.strip()), "").strip().strip("\"\u201c\u201d")
    line = re.sub(r"^=\s*", "", line)
    new, old = _plain(_WORD.findall(line)), _plain(_WORD.findall(_RUN.sub(" ", text)))
    if new.count(word.lower()) < 1 or any(w != word.lower() and w not in old for w in new):
        return ""
    gone = {w for w in old if w not in new and not re.fullmatch(r"spell\w*|spelt|it's|that's|the|an?|it|is|that|which|um|uh|no|i|mean|like|as|with|not|and|so", w)}
    return line if len(gone) <= 3 and len(new) * 2 >= len(set(old)) else ""


async def understood(text: str, provider=None) -> str:
    """`spelled_out`, and where no word was found that sounds like the letters, as the planner on this Mac reads it.
    `provider`: a function that makes it, called only then."""
    now, sure = _read(text)
    if sure or provider is None:
        return now
    word = _letters(_runs(_said_as_in(text))[0][0]).capitalize()
    said = ""
    try:
        model = provider()
        async with asyncio.timeout(TIMEOUT_S):
            async for chunk in model.stream([Message("user", PROMPT.format(text=text, word=word))], max_tokens=120):
                said += chunk
    except Exception:
        return now
    return checked(text, said, word) or now
